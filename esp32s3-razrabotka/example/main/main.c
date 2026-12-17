/* Учебный скелет ESP-IDF 5.3.2: обработка изображения без ИИ,
 * Калман по пеленгу с гироскопом, сервы, фонарик, батарея, кнопка.
 * Камера не подключена: кадр синтетический, тёмное пятно движется.
 * Настоящая камера подключается отдельным адаптером (компонент
 * esp32-camera из реестра, пины по схеме платы) и отдаёт grayscale
 * кадр с меткой времени в ту же функцию vision. */

#include <inttypes.h>
#include <math.h>
#include <stdbool.h>
#include <stdint.h>
#include <string.h>

#include "board_config.h"
#include "driver/gpio.h"
#include "driver/i2c_master.h"
#include "driver/ledc.h"
#include "driver/mcpwm_cmpr.h"
#include "driver/mcpwm_gen.h"
#include "driver/mcpwm_oper.h"
#include "driver/mcpwm_timer.h"
#include "esp_adc/adc_cali.h"
#include "esp_adc/adc_cali_scheme.h"
#include "esp_adc/adc_oneshot.h"
#include "esp_log.h"
#include "esp_ota_ops.h"
#include "esp_task_wdt.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/task.h"
#include "kalman_bearing.h"
#include "nvs_flash.h"
#include "vision_blob.h"

static const char *TAG = "tracking_skeleton";

typedef struct {
    int64_t time_us;
    bool found;
    float pan_deg;
    float tilt_deg;
    uint32_t area_px;
} log_event_t;

static QueueHandle_t s_log_queue;
static volatile bool s_button_pressed;

/* ---------------- кнопка: в ISR только флаг ---------------- */
static void IRAM_ATTR button_isr(void *arg)
{
    (void)arg;
    s_button_pressed = true;
}

static esp_err_t button_init(void)
{
    const gpio_config_t cfg = {
        .pin_bit_mask = 1ULL << BOARD_BUTTON_GPIO,
        .mode = GPIO_MODE_INPUT,
        .pull_up_en = GPIO_PULLUP_ENABLE,
        .pull_down_en = GPIO_PULLDOWN_DISABLE,
        .intr_type = GPIO_INTR_NEGEDGE,
    };
    esp_err_t err = gpio_config(&cfg);
    if (err != ESP_OK) {
        return err;
    }
    err = gpio_install_isr_service(0);
    if (err != ESP_OK && err != ESP_ERR_INVALID_STATE) {
        return err;
    }
    return gpio_isr_handler_add(BOARD_BUTTON_GPIO, button_isr, NULL);
}

/* ---------------- сервы MCPWM, новый API ---------------- */
static mcpwm_cmpr_handle_t s_pan_cmpr;
static mcpwm_cmpr_handle_t s_tilt_cmpr;

static esp_err_t servo_channel(mcpwm_timer_handle_t timer, int gpio,
                               mcpwm_cmpr_handle_t *out_cmpr)
{
    mcpwm_oper_handle_t oper = NULL;
    const mcpwm_operator_config_t oper_cfg = {.group_id = 0};
    esp_err_t err = mcpwm_new_operator(&oper_cfg, &oper);
    if (err != ESP_OK) {
        return err;
    }
    err = mcpwm_operator_connect_timer(oper, timer);
    if (err != ESP_OK) {
        return err;
    }
    const mcpwm_comparator_config_t cmpr_cfg = {
        .flags.update_cmp_on_tez = true,
    };
    err = mcpwm_new_comparator(oper, &cmpr_cfg, out_cmpr);
    if (err != ESP_OK) {
        return err;
    }
    err = mcpwm_comparator_set_compare_value(*out_cmpr, SERVO_CENTER_US);
    if (err != ESP_OK) {
        return err;
    }
    mcpwm_gen_handle_t gen = NULL;
    const mcpwm_generator_config_t gen_cfg = {.gen_gpio_num = gpio};
    err = mcpwm_new_generator(oper, &gen_cfg, &gen);
    if (err != ESP_OK) {
        return err;
    }
    err = mcpwm_generator_set_action_on_timer_event(
        gen, MCPWM_GEN_TIMER_EVENT_ACTION(MCPWM_TIMER_DIRECTION_UP,
                                          MCPWM_TIMER_EVENT_EMPTY,
                                          MCPWM_GEN_ACTION_HIGH));
    if (err != ESP_OK) {
        return err;
    }
    return mcpwm_generator_set_action_on_compare_event(
        gen, MCPWM_GEN_COMPARE_EVENT_ACTION(MCPWM_TIMER_DIRECTION_UP,
                                            *out_cmpr,
                                            MCPWM_GEN_ACTION_LOW));
}

static esp_err_t servos_init(void)
{
    mcpwm_timer_handle_t timer = NULL;
    const mcpwm_timer_config_t timer_cfg = {
        .group_id = 0,
        .clk_src = MCPWM_TIMER_CLK_SRC_DEFAULT,
        .resolution_hz = 1000000, /* 1 тик = 1 мкс */
        .period_ticks = 20000,    /* 50 Гц */
        .count_mode = MCPWM_TIMER_COUNT_MODE_UP,
    };
    esp_err_t err = mcpwm_new_timer(&timer_cfg, &timer);
    if (err != ESP_OK) {
        return err;
    }
    err = servo_channel(timer, BOARD_SERVO_PAN_GPIO, &s_pan_cmpr);
    if (err != ESP_OK) {
        return err;
    }
    err = servo_channel(timer, BOARD_SERVO_TILT_GPIO, &s_tilt_cmpr);
    if (err != ESP_OK) {
        return err;
    }
    err = mcpwm_timer_enable(timer);
    if (err != ESP_OK) {
        return err;
    }
    return mcpwm_timer_start_stop(timer, MCPWM_TIMER_START_NO_STOP);
}

static float clampf(float v, float lo, float hi)
{
    return v < lo ? lo : (v > hi ? hi : v);
}

static void servo_set_deg(mcpwm_cmpr_handle_t cmpr, float angle_deg,
                          float limit_deg)
{
    float a = clampf(angle_deg, -limit_deg, limit_deg);
    float us = SERVO_CENTER_US +
               a / limit_deg * (SERVO_MAX_US - SERVO_CENTER_US);
    us = clampf(us, SERVO_MIN_US, SERVO_MAX_US);
    mcpwm_comparator_set_compare_value(cmpr, (uint32_t)(us + 0.5f));
}

/* ---------------- фонарик LEDC ---------------- */
static esp_err_t light_init(void)
{
    const ledc_timer_config_t timer_cfg = {
        .speed_mode = LEDC_LOW_SPEED_MODE,
        .timer_num = LEDC_TIMER_0,
        .duty_resolution = LEDC_TIMER_10_BIT,
        .freq_hz = 5000,
        .clk_cfg = LEDC_AUTO_CLK,
    };
    esp_err_t err = ledc_timer_config(&timer_cfg);
    if (err != ESP_OK) {
        return err;
    }
    const ledc_channel_config_t ch_cfg = {
        .gpio_num = BOARD_LIGHT_GPIO,
        .speed_mode = LEDC_LOW_SPEED_MODE,
        .channel = LEDC_CHANNEL_0,
        .timer_sel = LEDC_TIMER_0,
        .duty = 0, /* старт выключен */
        .hpoint = 0,
    };
    return ledc_channel_config(&ch_cfg);
}

static void light_set_percent(int percent)
{
    int duty = clampf(percent, 0, 100) * 1023 / 100;
    ledc_set_duty(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_0, duty);
    ledc_update_duty(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_0);
}

/* ---------------- батарея ADC1 с калибровкой ---------------- */
static adc_oneshot_unit_handle_t s_adc;
static adc_cali_handle_t s_adc_cali;

static esp_err_t battery_init(void)
{
    const adc_oneshot_unit_init_cfg_t unit_cfg = {.unit_id = ADC_UNIT_1};
    esp_err_t err = adc_oneshot_new_unit(&unit_cfg, &s_adc);
    if (err != ESP_OK) {
        return err;
    }
    const adc_oneshot_chan_cfg_t chan_cfg = {
        .atten = ADC_ATTEN_DB_12,
        .bitwidth = ADC_BITWIDTH_DEFAULT,
    };
    err = adc_oneshot_config_channel(s_adc, ADC_CHANNEL_0, &chan_cfg);
    if (err != ESP_OK) {
        return err;
    }
    const adc_cali_curve_fitting_config_t cali_cfg = {
        .unit_id = ADC_UNIT_1,
        .chan = ADC_CHANNEL_0,
        .atten = ADC_ATTEN_DB_12,
        .bitwidth = ADC_BITWIDTH_DEFAULT,
    };
    return adc_cali_create_scheme_curve_fitting(&cali_cfg, &s_adc_cali);
}

static esp_err_t battery_mv(int *out_mv)
{
    int raw = 0;
    int pin_mv = 0;
    esp_err_t err = adc_oneshot_read(s_adc, ADC_CHANNEL_0, &raw);
    if (err != ESP_OK) {
        return err;
    }
    err = adc_cali_raw_to_voltage(s_adc_cali, raw, &pin_mv);
    if (err != ESP_OK) {
        return err;
    }
    *out_mv = pin_mv * BOARD_BATT_DIVIDER_X100 / 100;
    return ESP_OK;
}

/* ---------------- IMU MPU6050 по новому I2C API ---------------- */
static i2c_master_dev_handle_t s_imu;

static esp_err_t imu_init(void)
{
    const i2c_master_bus_config_t bus_cfg = {
        .clk_source = I2C_CLK_SRC_DEFAULT,
        .i2c_port = I2C_NUM_0,
        .scl_io_num = BOARD_I2C_SCL_GPIO,
        .sda_io_num = BOARD_I2C_SDA_GPIO,
        .glitch_ignore_cnt = 7,
        .flags.enable_internal_pullup = true, /* внешние подтяжки по расчёту шины */
    };
    i2c_master_bus_handle_t bus = NULL;
    esp_err_t err = i2c_new_master_bus(&bus_cfg, &bus);
    if (err != ESP_OK) {
        return err;
    }
    const i2c_device_config_t dev_cfg = {
        .dev_addr_length = I2C_ADDR_BIT_LEN_7,
        .device_address = 0x68,
        .scl_speed_hz = 400000,
    };
    err = i2c_master_bus_add_device(bus, &dev_cfg, &s_imu);
    if (err != ESP_OK) {
        return err;
    }
    uint8_t who = 0;
    err = i2c_master_transmit_receive(s_imu, (uint8_t[]){0x75}, 1, &who, 1, 100);
    if (err != ESP_OK) {
        return err;
    }
    if (who != 0x68) {
        return ESP_ERR_NOT_FOUND;
    }
    const uint8_t wake[] = {0x6B, 0x00}; /* PWR_MGMT_1: проснуться */
    return i2c_master_transmit(s_imu, wake, sizeof(wake), 100);
}

/* Гироскоп: угловая скорость основания, град/с. Знаки осей зависят
 * от монтажа IMU и проверяются на столе поворотом в известную сторону. */
static esp_err_t imu_gyro_deg_s(float *pan_deg_s, float *tilt_deg_s)
{
    uint8_t buf[6] = {0};
    esp_err_t err = i2c_master_transmit_receive(
        s_imu, (uint8_t[]){0x43}, 1, buf, sizeof(buf), 100);
    if (err != ESP_OK) {
        return err;
    }
    int16_t gx = (int16_t)((buf[0] << 8) | buf[1]);
    int16_t gz = (int16_t)((buf[4] << 8) | buf[5]);
    *tilt_deg_s = gx / 131.0f; /* диапазон +-250 град/с по умолчанию */
    *pan_deg_s = gz / 131.0f;
    return ESP_OK;
}

/* ---------------- синтетический кадр вместо камеры ---------------- */
static uint8_t s_frame[FRAME_W * FRAME_H];

static void synthetic_frame(int step)
{
    memset(s_frame, 200, sizeof(s_frame)); /* светлый фон */
    int cx = 40 + (step % 80);            /* тёмное пятно едет вправо */
    int cy = FRAME_H / 2;
    for (int y = cy - 8; y < cy + 8; y++) {
        for (int x = cx - 6; x < cx + 6; x++) {
            if (x >= 0 && x < FRAME_W && y >= 0 && y < FRAME_H) {
                s_frame[y * FRAME_W + x] = 30;
            }
        }
    }
    /* Чужое тёмное пятно в углу: компоненты и ворота не должны его хватать. */
    for (int y = 0; y < 10; y++) {
        for (int x = 0; x < 10; x++) {
            s_frame[y * FRAME_W + x] = 20;
        }
    }
}

/* ---------------- задачи ---------------- */
static void task_control(void *arg)
{
    (void)arg;
    esp_task_wdt_add(NULL);
    blob_tracker_t tracker;
    blob_tracker_init(&tracker, VISION_DARK_THRESHOLD, VISION_MIN_AREA_PX, 60.0f);
    kalman_bearing_t kalman;
    kalman_bearing_init(&kalman, 20.0f, 0.25f);

    TickType_t last = xTaskGetTickCount();
    int64_t last_us = esp_timer_get_time();
    int step = 0;
    int lost = 0;

    while (1) {
        vTaskDelayUntil(&last, pdMS_TO_TICKS(33));
        int64_t now_us = esp_timer_get_time();
        float dt = (now_us - last_us) / 1000000.0f;
        last_us = now_us;

        float gyro_pan = 0.0f, gyro_tilt = 0.0f;
        if (s_imu != NULL) {
            imu_gyro_deg_s(&gyro_pan, &gyro_tilt); /* ошибка = нет коррекции */
        }
        kalman_bearing_predict(&kalman, dt, gyro_pan, gyro_tilt);

        synthetic_frame(step++);
        blob_result_t blob = blob_tracker_process(&tracker, s_frame,
                                                  FRAME_W, FRAME_H);
        if (blob.found) {
            lost = 0;
            float pan_deg = (blob.cx_px / FRAME_W - 0.5f) * CAMERA_FOV_X_DEG;
            float tilt_deg = (0.5f - blob.cy_px / FRAME_H) * CAMERA_FOV_Y_DEG;
            kalman_bearing_update(&kalman, pan_deg, tilt_deg);
            servo_set_deg(s_pan_cmpr, kalman.pan.angle_deg, SERVO_PAN_LIMIT_DEG);
            servo_set_deg(s_tilt_cmpr, kalman.tilt.angle_deg,
                          SERVO_TILT_LIMIT_DEG);
            light_set_percent(60);
        } else if (++lost > 30) {
            /* Цель потеряна дольше секунды: безопасное состояние скелета —
             * центр и свет выключен, а не продолжение по старому прогнозу. */
            servo_set_deg(s_pan_cmpr, 0.0f, SERVO_PAN_LIMIT_DEG);
            servo_set_deg(s_tilt_cmpr, 0.0f, SERVO_TILT_LIMIT_DEG);
            light_set_percent(0);
        }

        if (s_button_pressed) {
            s_button_pressed = false;
            ESP_LOGI(TAG, "кнопка: запрос обслуживания, контур не блокируем");
        }

        log_event_t ev = {
            .time_us = now_us,
            .found = blob.found,
            .pan_deg = kalman.pan.angle_deg,
            .tilt_deg = kalman.tilt.angle_deg,
            .area_px = blob.area_px,
        };
        xQueueSend(s_log_queue, &ev, 0); /* переполнение = потеря лога, не контура */
        esp_task_wdt_reset(); /* кормим только после завершённого цикла */
    }
}

static void task_log(void *arg)
{
    (void)arg;
    esp_task_wdt_add(NULL);
    log_event_t ev;
    int count = 0;
    while (1) {
        if (xQueueReceive(s_log_queue, &ev, pdMS_TO_TICKS(1000)) == pdTRUE) {
            if (++count % 30 == 0) {
                int mv = 0;
                esp_err_t err = battery_mv(&mv);
                ESP_LOGI(TAG, "found=%d pan=%.1f tilt=%.1f area=%" PRIu32 " batt=%s%d mV",
                         ev.found, ev.pan_deg, ev.tilt_deg, ev.area_px,
                         err == ESP_OK ? "" : "err ", mv);
            }
        }
        esp_task_wdt_reset();
    }
}

void app_main(void)
{
    esp_err_t err = nvs_flash_init();
    if (err == ESP_ERR_NVS_NO_FREE_PAGES ||
        err == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        ESP_ERROR_CHECK(nvs_flash_erase());
        err = nvs_flash_init();
    }
    ESP_ERROR_CHECK(err);

    /* Выходы сначала в безопасном: сервы центр, свет выключен. */
    ESP_ERROR_CHECK(servos_init());
    ESP_ERROR_CHECK(light_init());
    light_set_percent(0);
    ESP_ERROR_CHECK(button_init());
    ESP_ERROR_CHECK(battery_init());
    err = imu_init();
    if (err != ESP_OK) {
        ESP_LOGW(TAG, "IMU не найден (%s), работаем без гироскопа",
                 esp_err_to_name(err));
        s_imu = NULL;
    }

    s_log_queue = xQueueCreate(16, sizeof(log_event_t));
    configASSERT(s_log_queue != NULL);

    /* Приоритеты ниже системных радио-задач, контур на ядре 1,
     * лог на ядре 0: связь и лог не спорят с контуром. */
    xTaskCreatePinnedToCore(task_control, "control", 8192, NULL, 5, NULL, 1);
    xTaskCreatePinnedToCore(task_log, "log", 4096, NULL, 2, NULL, 0);

    /* Подтверждение OTA только после успешной инициализации железа.
     * В ответственном изделии сюда добавляются самопроверки по ТЗ. */
    esp_ota_mark_app_valid_cancel_rollback();
    ESP_LOGI(TAG, "скелет запущен, кадр синтетический");
}
