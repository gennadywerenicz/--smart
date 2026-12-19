/* Кирпич-датчик ESP32-C3.
 * Цикл состояниями: ПРОСНУЛСЯ -> ЗАМЕР -> ПЕРЕДАЧА -> СОН.
 * Спящий кирпич не ретранслятор: шлёт ESP-NOW напрямую базе. */
#include <string.h>
#include "config.h"
#include "kirpich_logic.h"
#include "driver/adc.h"
#include "driver/gpio.h"
#include "driver/i2c.h"
#include "esp_log.h"
#include "esp_now.h"
#include "esp_sleep.h"
#include "esp_task_wdt.h"
#include "esp_wifi.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "nvs_flash.h"

static const char *TAG = "kirpich";

/* Буфер в RTC-памяти: переживает глубокий сон, не переживает разрядку.
 * 128 измерений при замере раз в 5 минут — около 10 часов без связи. */
#define BUFFER_SIZE 128
RTC_DATA_ATTR static measurement_t s_buffer[BUFFER_SIZE];
RTC_DATA_ATTR static uint32_t s_buf_head;
RTC_DATA_ATTR static uint32_t s_buf_count;
RTC_DATA_ATTR static uint32_t s_seq;
RTC_DATA_ATTR static uint8_t s_channel;      /* найденный канал базы, 0 = ещё не искали */
RTC_DATA_ATTR static uint8_t s_base_mac[6];  /* MAC базы из её маяка */

static volatile bool s_send_done;
static volatile bool s_send_ok;
static volatile bool s_beacon_found;
static uint8_t s_beacon_mac[6];
static uint8_t s_beacon_channel;

static void on_sent(const uint8_t *mac, esp_now_send_status_t status)
{
    s_send_ok = (status == ESP_NOW_SEND_SUCCESS);
    s_send_done = true;
}

static float read_moisture_pct(bool *valid)
{
    adc1_config_width(ADC_WIDTH_BIT_12);
    adc1_config_channel_atten(ADC1_CHANNEL_2, ADC_ATTEN_DB_11);
    int raw = adc1_get_raw(ADC1_CHANNEL_2);
    /* Сырое у самой земли или питания — датчик не подключён. */
    *valid = (raw > 50 && raw < 4045);
    float pct = 100.0f * (MOISTURE_RAW_DRY - raw) /
                (float)(MOISTURE_RAW_DRY - MOISTURE_RAW_WET);
    if (pct < 0) pct = 0;
    if (pct > 100) pct = 100;
    return pct;
}

static float read_battery_v(bool *valid)
{
    adc1_config_channel_atten(ADC1_CHANNEL_3, ADC_ATTEN_DB_11);
    int raw = adc1_get_raw(ADC1_CHANNEL_3);
    float v = raw / 4095.0f * 3.3f * 2.0f; /* делитель 1:2 */
    *valid = (v >= 2.5f && v <= 5.0f); /* нет делителя — нет флага */
    return v;
}

/* DS18B20 одним проводом, минимальный битбанг без библиотеки. */
static void ow_write_bit(int bit)
{
    gpio_set_direction(PIN_DS18B20, GPIO_MODE_OUTPUT);
    gpio_set_level(PIN_DS18B20, 0);
    esp_rom_delay_us(bit ? 6 : 60);
    gpio_set_level(PIN_DS18B20, 1);
    esp_rom_delay_us(bit ? 64 : 10);
}
static int ow_read_bit(void)
{
    gpio_set_direction(PIN_DS18B20, GPIO_MODE_OUTPUT);
    gpio_set_level(PIN_DS18B20, 0);
    esp_rom_delay_us(6);
    gpio_set_direction(PIN_DS18B20, GPIO_MODE_INPUT);
    esp_rom_delay_us(9);
    int v = gpio_get_level(PIN_DS18B20);
    esp_rom_delay_us(55);
    return v;
}
static bool ow_reset(void)
{
    gpio_set_direction(PIN_DS18B20, GPIO_MODE_OUTPUT);
    gpio_set_level(PIN_DS18B20, 0);
    esp_rom_delay_us(480);
    gpio_set_direction(PIN_DS18B20, GPIO_MODE_INPUT);
    esp_rom_delay_us(70);
    int present = !gpio_get_level(PIN_DS18B20);
    esp_rom_delay_us(410);
    return present;
}
static void ow_write_byte(uint8_t b)
{
    for (int i = 0; i < 8; i++) ow_write_bit((b >> i) & 1);
}
static uint8_t ow_read_byte(void)
{
    uint8_t b = 0;
    for (int i = 0; i < 8; i++) b |= ow_read_bit() << i;
    return b;
}
static float read_soil_temp_c(bool *valid)
{
    *valid = false;
    if (!ow_reset()) return -100.0f;
    ow_write_byte(0xCC); /* Skip ROM, датчик один */
    ow_write_byte(0x44); /* Convert T */
    vTaskDelay(pdMS_TO_TICKS(750));
    if (!ow_reset()) return -100.0f;
    ow_write_byte(0xCC);
    ow_write_byte(0xBE); /* Read Scratchpad */
    uint8_t lo = ow_read_byte(), hi = ow_read_byte();
    int16_t raw = (hi << 8) | lo;
    float t = raw / 16.0f;
    *valid = (t >= -30.0f && t <= 70.0f);
    return t;
}

/* SHT31 по I2C: команда 0x2400, одиночный замер без подогрева. */
static bool read_air(float *temp_c, float *rh_pct)
{
    i2c_config_t cfg = { .mode = I2C_MODE_MASTER,
        .sda_io_num = PIN_I2C_SDA, .scl_io_num = PIN_I2C_SCL,
        .sda_pullup_en = GPIO_PULLUP_ENABLE, .scl_pullup_en = GPIO_PULLUP_ENABLE,
        .master.clk_speed = 100000 };
    i2c_param_config(I2C_NUM_0, &cfg);
    i2c_driver_install(I2C_NUM_0, cfg.mode, 0, 0, 0);
    uint8_t cmd[2] = {0x24, 0x00};
    bool ok = i2c_master_write_to_device(I2C_NUM_0, SHT31_ADDR, cmd, 2,
                                         pdMS_TO_TICKS(100)) == ESP_OK;
    if (ok) {
        vTaskDelay(pdMS_TO_TICKS(20));
        uint8_t d[6];
        ok = i2c_master_read_from_device(I2C_NUM_0, SHT31_ADDR, d, 6,
                                         pdMS_TO_TICKS(100)) == ESP_OK;
        if (ok) {
            uint16_t rt = (d[0] << 8) | d[1];
            uint16_t rr = (d[3] << 8) | d[4];
            *temp_c = -45.0f + 175.0f * rt / 65535.0f;
            *rh_pct = 100.0f * rr / 65535.0f;
        }
    }
    i2c_driver_delete(I2C_NUM_0);
    return ok;
}

static void on_recv(const esp_now_recv_info_t *info, const uint8_t *data, int len)
{
    if (len != sizeof(baza_beacon_t)) return;
    baza_beacon_t b;
    memcpy(&b, data, sizeof(b));
    if (b.magic != BAZA_BEACON_MAGIC) return;
    memcpy(s_beacon_mac, info->src_addr, 6);
    s_beacon_channel = b.channel;
    s_beacon_found = true;
}

/* Поиск базы по маяку: сначала запомненный канал, потом все 1..13.
 * База шлёт маяк каждые 400 мс, на канале ждём 500 мс. */
static bool find_baza(void)
{
    uint8_t order[13];
    int n = 0;
    if (s_channel >= 1 && s_channel <= 13) order[n++] = s_channel;
    for (uint8_t ch = 1; ch <= 13; ch++)
        if (ch != s_channel) order[n++] = ch;
    for (int i = 0; i < n; i++) {
        s_beacon_found = false;
        esp_wifi_set_channel(order[i], WIFI_SECOND_CHAN_NONE);
        for (int w = 0; w < 50 && !s_beacon_found; w++)
            vTaskDelay(pdMS_TO_TICKS(10));
        esp_task_wdt_reset();
        if (s_beacon_found) {
            s_channel = s_beacon_channel ? s_beacon_channel : order[i];
            memcpy(s_base_mac, s_beacon_mac, 6);
            ESP_LOGI(TAG, "база найдена: канал %d", s_channel);
            return true;
        }
    }
    ESP_LOGW(TAG, "маяк базы не найден, данные остались в буфере");
    return false;
}

static bool send_measurement(const measurement_t *m)
{
    s_send_done = false;
    if (esp_now_send(s_base_mac, (const uint8_t *)m, sizeof(*m)) != ESP_OK)
        return false;
    for (int i = 0; i < 100 && !s_send_done; i++)
        vTaskDelay(pdMS_TO_TICKS(10));
    return s_send_done && s_send_ok;
}

void app_main(void)
{
    esp_task_wdt_config_t wdt = { .timeout_ms = 20000, .idle_core_mask = 0,
                                  .trigger_panic = true };
    esp_task_wdt_init(&wdt);
    esp_task_wdt_add(NULL);

    /* ЗАМЕР */
    measurement_t m = {0};
    m.brick_id = BRICK_ID;
    m.seq = ++s_seq;
    bool v_moist, v_soil, v_batt;
    m.soil_moist_pct = read_moisture_pct(&v_moist);
    m.soil_temp_c = read_soil_temp_c(&v_soil);
    bool v_air = read_air(&m.air_temp_c, &m.air_rh_pct);
    if (!v_air) { m.air_temp_c = 0; m.air_rh_pct = 0; }
    m.battery_v = read_battery_v(&v_batt);
    /* Отсутствующий датчик — флаг снят, пакет всё равно уходит. */
    m.valid_mask = (v_moist ? MEAS_VALID_MOISTURE : 0) |
                   (v_soil ? MEAS_VALID_SOIL_TEMP : 0) |
                   (v_air ? MEAS_VALID_AIR : 0) |
                   (v_batt ? MEAS_VALID_BATTERY : 0);
    if (m.valid_mask != (MEAS_VALID_MOISTURE | MEAS_VALID_SOIL_TEMP |
                         MEAS_VALID_AIR | MEAS_VALID_BATTERY))
        ESP_LOGW(TAG, "нет части датчиков, valid_mask=0x%02x", m.valid_mask);
    m.ph_valid = false; /* pH только от pH-врача, позже */

    if (!measurement_plausible(&m)) {
        ESP_LOGW(TAG, "выброс отброшен, в эфир мусор не летит");
    } else {
        /* В буфер сначала: если база не ответит, досшлём в следующий раз. */
        s_buffer[s_buf_head] = m;
        s_buf_head = (s_buf_head + 1) % BUFFER_SIZE;
        if (s_buf_count < BUFFER_SIZE) s_buf_count++;

        /* ПЕРЕДАЧА */
        nvs_flash_init();
        esp_netif_init();
        esp_event_loop_create_default();
        wifi_init_config_t wc = WIFI_INIT_CONFIG_DEFAULT();
        esp_wifi_init(&wc);
        esp_wifi_set_mode(WIFI_MODE_STA);
        esp_wifi_start();
        esp_now_init();
        esp_now_register_send_cb(on_sent);
        esp_now_register_recv_cb(on_recv);

        uint32_t sent = 0;
        if (find_baza()) {
            esp_wifi_set_channel(s_channel, WIFI_SECOND_CHAN_NONE);
            esp_now_peer_info_t peer = { .channel = s_channel, .encrypt = false };
            memcpy(peer.peer_addr, s_base_mac, 6);
            esp_now_add_peer(&peer);
            /* Шлём всё накопленное от старого к новому, чистим по подтверждению. */
            uint32_t start = (s_buf_head + BUFFER_SIZE - s_buf_count) % BUFFER_SIZE;
            for (uint32_t i = 0; i < s_buf_count; i++) {
                if (!send_measurement(&s_buffer[(start + i) % BUFFER_SIZE])) break;
                sent++;
            }
        }
        s_buf_count -= sent;
        ESP_LOGI(TAG, "отправлено %lu, в буфере осталось %lu",
                 (unsigned long)sent, (unsigned long)s_buf_count);
    }

    /* СОН */
    esp_sleep_enable_timer_wakeup((uint64_t)SLEEP_SECONDS * 1000000ULL);
    esp_deep_sleep_start();
}
