/* main.c - прошивка дозиметра на ESP32-C3.
 *
 * Что делает:
 *   - считает импульсы трубки прерыванием по GPIO (вход от
 *     компаратора/транзистора, см. docs/01-shema.md);
 *   - раз в секунду отдаёт счёт ядру dozimetr.c;
 *   - печатает в USB-UART: мкЗв/ч, CPM, ошибку, уровень, дозу;
 *   - щёлкает зуммером на каждый импульс (как настоящий дозиметр:
 *     частота щелчков - самый честный индикатор);
 *   - на WARNING и выше - тревожный сигнал и красный светодиод;
 *   - следит за высоким напряжением через делитель на АЦП:
 *     нет 400 В - прибор не имеет права показывать "всё чисто".
 *
 * Пины - в одном месте ниже, под свою плату правь здесь.
 *
 * Идея: Геннадий Веренич · Реализация: Muse
 */
#include <stdio.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "driver/gpio.h"
#include "driver/ledc.h"
#include "esp_adc/adc_oneshot.h"
#include "esp_log.h"
#include "dozimetr.h"

static const char *TAG = "dozimetr";

/* ---------- Пины и настройки платы ---------- */
#define PIN_PULSE    GPIO_NUM_4   /* импульсы от компаратора, фронт вниз */
#define PIN_BUZZER   GPIO_NUM_5   /* пассивный зуммер через транзистор */
#define PIN_LED_RED  GPIO_NUM_6   /* красный светодиод тревоги */
#define PIN_LED_GRN  GPIO_NUM_7   /* зелёный: фон в норме, HV есть */
#define PIN_PWM_HV   GPIO_NUM_3   /* ШИМ на ключ HV-преобразователя */
#define ADC_CH_HV    ADC_CHANNEL_0 /* GPIO0: делитель 400 В -> АЦП */

/* Делитель контроля HV: 100 МОм / 820 кОм.
 * 400 В * 0,82 / 100,82 = 3,25 В на АЦП. Ток делителя 4 мкА -
 * преобразователь его не заметит. Резистор 100 МОм - цепочка
 * из нескольких обычных, один резистор 400 В может не держать
 * по напряжению, см. docs/01-shema.md. */
#define HV_DIVIDER_RATIO 122.9f   /* 100,82 / 0,82 */
#define HV_OK_MIN_V 350.0f        /* ниже - плато трубки кончилось */
#define HV_OK_MAX_V 475.0f        /* выше - паспортный предел СБМ-20 */
#define HV_TARGET_V 400.0f

/* ШИМ преобразователя: частота и стартовая скважность.
 * Скважность подстраивает регулятор ниже по обратной связи.
 * Конкретные цифры зависят от трансформатора/дроселя,
 * см. docs/01-shema.md, раздел настройки. */
#define HV_PWM_FREQ_HZ 50000
#define HV_PWM_DUTY_START 60      /* из 255, старт мягкий */

/* Калибровочный коэффициент: 0 = по умолчанию 0,0076.
 * После калибровки по эталону вписать сюда своё число. */
#define CAL_USV_PER_CPM 0.0f

static volatile uint32_t pulse_counter = 0;
static doz_t doz;

/* Прерывание: только счётчик. Никаких printf и задержек здесь. */
static void IRAM_ATTR pulse_isr(void *arg)
{
    (void)arg;
    pulse_counter++;
}

/* Короткий щелчок зуммера на импульс. Вызывается из задачи,
 * не из прерывания: на фоне 1 имп/с щелчок слышно, на высоком
 * фоне щелчки сливаются в треск - так и должно быть. */
static void click(void)
{
    gpio_set_level(PIN_BUZZER, 1);
    esp_rom_delay_us(800);
    gpio_set_level(PIN_BUZZER, 0);
}

static adc_oneshot_unit_handle_t adc;
static float hv_voltage(void)
{
    int raw = 0;
    adc_oneshot_read(adc, ADC_CH_HV, &raw);
    float v_adc = (float)raw / 4095.0f * 3.3f; /* грубо, без калибровки АЦП */
    return v_adc * HV_DIVIDER_RATIO;
}

static void hv_pwm_set_duty(uint32_t duty)
{
    ledc_set_duty(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_0, duty);
    ledc_update_duty(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_0);
}

void app_main(void)
{
    /* Вход импульсов */
    gpio_config_t in = {
        .pin_bit_mask = 1ULL << PIN_PULSE,
        .mode = GPIO_MODE_INPUT,
        .pull_up_en = GPIO_PULLUP_ENABLE,
        .intr_type = GPIO_INTR_NEGEDGE,
    };
    gpio_config(&in);
    gpio_install_isr_service(0);
    gpio_isr_handler_add(PIN_PULSE, pulse_isr, NULL);

    /* Выходы */
    gpio_config_t out = {
        .pin_bit_mask = (1ULL << PIN_BUZZER) | (1ULL << PIN_LED_RED)
                      | (1ULL << PIN_LED_GRN),
        .mode = GPIO_MODE_OUTPUT,
    };
    gpio_config(&out);

    /* АЦП контроля HV */
    adc_oneshot_unit_init_cfg_t adc_cfg = { .unit_id = ADC_UNIT_1 };
    adc_oneshot_new_unit(&adc_cfg, &adc);
    adc_oneshot_chan_cfg_t ch_cfg = {
        .atten = ADC_ATTEN_DB_12,
        .bitwidth = ADC_BITWIDTH_DEFAULT,
    };
    adc_oneshot_config_channel(adc, ADC_CH_HV, &ch_cfg);

    /* ШИМ HV-преобразователя */
    ledc_timer_config_t timer = {
        .speed_mode = LEDC_LOW_SPEED_MODE,
        .timer_num = LEDC_TIMER_0,
        .duty_resolution = LEDC_TIMER_8_BIT,
        .freq_hz = HV_PWM_FREQ_HZ,
        .clk_cfg = LEDC_AUTO_CLK,
    };
    ledc_timer_config(&timer);
    ledc_channel_config_t chan = {
        .speed_mode = LEDC_LOW_SPEED_MODE,
        .channel = LEDC_CHANNEL_0,
        .timer_sel = LEDC_TIMER_0,
        .gpio_num = PIN_PWM_HV,
        .duty = HV_PWM_DUTY_START,
    };
    ledc_channel_config(&chan);

    doz_init(&doz, CAL_USV_PER_CPM);
    uint32_t duty = HV_PWM_DUTY_START;
    uint32_t prev_total = 0;

    ESP_LOGI(TAG, "dozimetr SBM-20 start, HV ramp...");

    while (1) {
        vTaskDelay(pdMS_TO_TICKS(1000));

        /* Регулятор HV: простой пропорциональный шаг раз в секунду.
         * Плато трубки широкое (350-475 В), точность тут не нужна,
         * нужна стабильность внутри плато. */
        float hv = hv_voltage();
        if (hv < HV_TARGET_V - 10.0f && duty < 200) duty += 2;
        else if (hv > HV_TARGET_V + 10.0f && duty > 10) duty -= 2;
        hv_pwm_set_duty(duty);
        doz.hv_ok = (hv >= HV_OK_MIN_V && hv <= HV_OK_MAX_V);

        /* Импульсы за прошедшую секунду */
        uint32_t total = pulse_counter;
        uint32_t per_sec = total - prev_total;
        prev_total = total;
        doz_tick_1s(&doz, per_sec);

        /* Щелчки: на фоне щёлкаем по одному, при треске - один
         * длинный, чтобы не вешать задачу. */
        if (per_sec > 0 && per_sec <= 5) {
            for (uint32_t i = 0; i < per_sec; i++) click();
        } else if (per_sec > 5) {
            click();
        }

        doz_level_t lvl = doz_level(&doz);
        bool alarm = doz.hv_ok && lvl >= DOZ_WARNING;
        gpio_set_level(PIN_LED_RED, alarm ? 1 : 0);
        gpio_set_level(PIN_LED_GRN,
                       (doz.hv_ok && lvl == DOZ_OK) ? 1 : 0);
        if (alarm) {
            /* Тревога: три коротких сигнала поверх щелчков. */
            for (int i = 0; i < 3; i++) {
                gpio_set_level(PIN_BUZZER, 1);
                vTaskDelay(pdMS_TO_TICKS(60));
                gpio_set_level(PIN_BUZZER, 0);
                vTaskDelay(pdMS_TO_TICKS(60));
            }
        }

        if (!doz.hv_ok) {
            /* Нет высокого - нет измерения. Молчащий прибор при
             * мёртвом преобразователе выглядит как "чисто", это
             * самая опасная ложь дозиметра. Кричим об этом. */
            ESP_LOGW(TAG, "HV FAIL: %.0f V (duty %lu) - NET IZMERENIYA",
                     hv, (unsigned long)duty);
        } else {
            ESP_LOGI(TAG,
                     "%.3f uSv/h  CPM %.0f  +/-%0.0f%%  %s  "
                     "doza %.2f uSv  HV %.0f V",
                     doz_usv_h(&doz), doz_cpm(&doz),
                     doz_rel_error(&doz) * 100.0f,
                     doz_level_name(lvl), doz_dose_usv(&doz), hv);
        }
    }
}
