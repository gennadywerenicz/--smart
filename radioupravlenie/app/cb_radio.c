/* Реализация cb_radio.h: PTT + LEDC-тоны + АЦП DMA + демодулятор.
 *
 * Передача: LEDC генерирует квадратный тон 1200/2200 Гц, esp_timer
 * переключает частоту по битам потока rc_afsk (период 833 мкс).
 * Квадрат сглаживает внешний RC-фильтр, остальное дорезает
 * микрофонный тракт станции (300..3000 Гц); демодулятор смотрит
 * только основную гармонику, ему этого хватает (хост-тест с
 * квадратом через RC — tests/test_cb.c).
 *
 * Приём: АЦП непрерывным DMA 9600 Гц, отсчёты в демодулятор
 * rc_afsk. Во время своей передачи приём глушится: станция в TX
 * обычно молчит динамиком, но самопрослушивание и щелчки PTT
 * демодулятору ни к чему. */
#include "cb_radio.h"
#include <string.h>
#include <math.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "freertos/semphr.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "driver/gpio.h"
#include "driver/ledc.h"
#include "esp_adc/adc_continuous.h"
#include "rc_config.h"
#include "rc_afsk.h"

static const char *TAG = "cb";
static uint32_t now_ms(void) { return (uint32_t)(esp_timer_get_time() / 1000); }

static cb_radio_rx_cb_t s_rx_cb;
static void *s_rx_user;
static rc_afsk_rx_t s_demod;
static volatile bool s_tx_active;
static volatile uint32_t s_rx_gate_until_ms;  /* глушить приём до этого времени */
static volatile uint32_t s_rms_raw;           /* сглаженный RMS звука, отсчёты АЦП */

/* ---------- передача: битовый секвенсор на esp_timer ---------- */
#define CB_MAX_BITS 512   /* преамбула 300 + синхро 16 + кадр 112 + хвост 24 = 452 */
static uint8_t s_bits[CB_MAX_BITS];
static volatile int s_bit_idx, s_bit_count, s_bit_freq;
static esp_timer_handle_t s_bit_timer;
static SemaphoreHandle_t s_tx_done;

static void bit_timer_cb(void *arg)
{
    if (s_bit_idx >= s_bit_count) {
        esp_timer_stop(s_bit_timer);
        ledc_set_duty(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_0, 0);
        ledc_update_duty(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_0);
        xSemaphoreGive(s_tx_done);
        return;
    }
    int freq = s_bits[s_bit_idx++] ? RC_AFSK_MARK_HZ : RC_AFSK_SPACE_HZ;
    if (freq != s_bit_freq) {
        s_bit_freq = freq;
        ledc_set_freq(LEDC_LOW_SPEED_MODE, LEDC_TIMER_0, (uint32_t)freq);
    }
}

static void ptt_set(bool on)
{
    int level = on ? RC_CB_PTT_ACTIVE_HIGH : !RC_CB_PTT_ACTIVE_HIGH;
    gpio_set_level(RC_CB_PTT_GPIO, level);
}

bool cb_radio_send(const rc_cb_frame_t *f)
{
    uint8_t frame[RC_CB_FRAME_SIZE];
    if (rc_cb_encode(f, frame, sizeof(frame)) != RC_CB_FRAME_SIZE) return false;

    rc_afsk_tx_t tx;
    rc_afsk_tx_init(&tx, frame, sizeof(frame), RC_CB_PREAMBLE_MS, 0);
    s_bit_count = 0;
    int bit;
    while ((bit = rc_afsk_tx_next_bit(&tx)) >= 0 && s_bit_count < CB_MAX_BITS)
        s_bits[s_bit_count++] = (uint8_t)bit;

    s_tx_active = true;
    ptt_set(true);
    vTaskDelay(pdMS_TO_TICKS(RC_CB_PTT_LEAD_MS));  /* передатчик станции встал */

    s_bit_idx = 1;                                  /* первый бит — сразу */
    s_bit_freq = s_bits[0] ? RC_AFSK_MARK_HZ : RC_AFSK_SPACE_HZ;
    ledc_set_freq(LEDC_LOW_SPEED_MODE, LEDC_TIMER_0, (uint32_t)s_bit_freq);
    ledc_set_duty(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_0, 512);  /* 50% из 10 бит */
    ledc_update_duty(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_0);
    esp_timer_start_periodic(s_bit_timer, 1000000 / RC_AFSK_BAUD);  /* 833 мкс */
    xSemaphoreTake(s_tx_done, pdMS_TO_TICKS(3000)); /* посылка ~0.38 с, запас есть */

    vTaskDelay(pdMS_TO_TICKS(RC_CB_PTT_TAIL_MS));
    ptt_set(false);
    s_rx_gate_until_ms = now_ms() + 100;            /* щелчок отпускания PTT */
    s_tx_active = false;
    return true;
}

bool cb_radio_channel_busy(void)
{
    return s_tx_active || s_rms_raw > RC_CB_BUSY_RMS_RAW;
}

uint32_t cb_radio_level_rms(void) { return s_rms_raw; }

/* ---------- приём: АЦП DMA -> демодулятор ---------- */
static void cb_rx_task(void *arg)
{
    adc_continuous_handle_t adc = (adc_continuous_handle_t)arg;
    static uint8_t buf[1024];
    uint8_t frame[RC_CB_FRAME_SIZE];
    while (1) {
        uint32_t got = 0;
        esp_err_t err = adc_continuous_read(adc, buf, sizeof(buf), &got, 100);
        if (err != ESP_OK || got == 0) continue;
        bool gated = s_tx_active || now_ms() < s_rx_gate_until_ms;
        double sum_sq = 0;
        int n = 0;
        for (uint32_t i = 0; i + sizeof(adc_digi_output_data_t) <= got;
             i += sizeof(adc_digi_output_data_t)) {
            adc_digi_output_data_t *p = (adc_digi_output_data_t *)(buf + i);
            if (p->type2.channel != RC_CB_AUDIO_ADC_CH) continue;
            int raw = (int)p->type2.data;          /* 12 бит, центр ~2048 */
            int centered = raw - 2048;
            sum_sq += (double)centered * centered;
            n++;
            if (gated) continue;
            size_t flen = 0;
            /* Масштаб x16: демодулятору удобнее амплитуды порядка тысяч. */
            if (rc_afsk_rx_push(&s_demod, (int16_t)(centered * 16),
                                frame, sizeof(frame), &flen)) {
                rc_cb_frame_t f;
                if (rc_cb_decode(frame, flen, &f)) {
                    ESP_LOGI(TAG, "CB RX type=%u src=%u seq=%u mask=0x%04x aux=%u",
                             f.type, f.src, f.seq, f.mask, f.aux);
                    if (s_rx_cb) s_rx_cb(&f, s_rx_user);
                } else {
                    ESP_LOGD(TAG, "CB кадр с битым CRC отброшен");
                }
            }
        }
        if (n > 0) {
            uint32_t rms = (uint32_t)sqrt(sum_sq / n);
            /* Сглаживание ~несколько чанков: одиночный щелчок не = занятый канал */
            s_rms_raw = (s_rms_raw * 3 + rms) / 4;
        }
        if (gated) rc_afsk_rx_init(&s_demod, RC_CB_FRAME_SIZE);
    }
}

bool cb_radio_init(cb_radio_rx_cb_t cb, void *user)
{
    s_rx_cb = cb;
    s_rx_user = user;
    rc_afsk_rx_init(&s_demod, RC_CB_FRAME_SIZE);
    s_tx_done = xSemaphoreCreateBinary();

    gpio_config_t ptt = { .pin_bit_mask = 1ULL << RC_CB_PTT_GPIO,
                          .mode = GPIO_MODE_OUTPUT };
    gpio_config(&ptt);
    ptt_set(false);

    ledc_timer_config_t lt = { .speed_mode = LEDC_LOW_SPEED_MODE,
                               .duty_resolution = LEDC_TIMER_10_BIT,
                               .timer_num = LEDC_TIMER_0,
                               .freq_hz = RC_AFSK_MARK_HZ,
                               .clk_cfg = LEDC_AUTO_CLK };
    if (ledc_timer_config(&lt) != ESP_OK) { ESP_LOGE(TAG, "LEDC timer fail"); return false; }
    ledc_channel_config_t lc = { .gpio_num = RC_CB_AUDIO_TX_GPIO,
                                 .speed_mode = LEDC_LOW_SPEED_MODE,
                                 .channel = LEDC_CHANNEL_0,
                                 .timer_sel = LEDC_TIMER_0,
                                 .duty = 0, .hpoint = 0 };
    if (ledc_channel_config(&lc) != ESP_OK) { ESP_LOGE(TAG, "LEDC channel fail"); return false; }

    esp_timer_create_args_t ta = { .callback = bit_timer_cb, .name = "cb_bits" };
    if (esp_timer_create(&ta, &s_bit_timer) != ESP_OK) {
        ESP_LOGE(TAG, "esp_timer fail");
        return false;
    }

    adc_continuous_handle_cfg_t hc = { .max_store_buf_size = 8192,
                                       .conv_frame_size = 256 };
    adc_continuous_handle_t adc = NULL;
    if (adc_continuous_new_handle(&hc, &adc) != ESP_OK) {
        ESP_LOGE(TAG, "ADC continuous handle fail");
        return false;
    }
    adc_digi_pattern_config_t pattern = {
        .atten = ADC_ATTEN_DB_12,
        .channel = RC_CB_AUDIO_ADC_CH,
        .unit = ADC_UNIT_1,
        .bit_width = SOC_ADC_DIGI_MAX_BITWIDTH,
    };
    adc_continuous_config_t ac = {
        .pattern_num = 1,
        .adc_pattern = &pattern,
        .sample_freq_hz = RC_AFSK_SAMPLE_RATE,
        .conv_mode = ADC_CONV_SINGLE_UNIT_1,
        .format = ADC_DIGI_OUTPUT_FORMAT_TYPE2,
    };
    if (adc_continuous_config(adc, &ac) != ESP_OK ||
        adc_continuous_start(adc) != ESP_OK) {
        ESP_LOGE(TAG, "ADC continuous config/start fail");
        return false;
    }
    xTaskCreate(cb_rx_task, "cb_rx", 6144, adc, 6, NULL);
    ESP_LOGI(TAG, "CB-радио готово: PTT GPIO%d, тон GPIO%d, звук ADC ch%d",
             RC_CB_PTT_GPIO, RC_CB_AUDIO_TX_GPIO, RC_CB_AUDIO_ADC_CH);
    return true;
}
