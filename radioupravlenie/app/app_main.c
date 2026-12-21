/* Радиоуправление: один код — четыре роли.
 *   RC_ROLE_TX     передатчик: дискретные входы -> CONTROL, принимает телеметрию
 *   RC_ROLE_RX     приёмник: CONTROL -> дискретные выходы, шлёт телеметрию
 *   RC_ROLE_BRIDGE мост: ESP-NOW <-> LoRa (1..4 модуля), телеметрия тоже
 *   RC_ROLE_BRIDGE_CB мост: ESP-NOW <-> CB 27 МГц (заводская станция, AFSK)
 *   RC_ROLE_RELAY  чистый ретранслятор ESP-NOW (дальность цепочкой узлов)
 * Минимум без LoRa: TX-C3 + RX-C3 по ESP-NOW, обратная связь обязательна.
 * Любой узел с RC_RELAY_ENABLE пересылает чужие кадры своей пары дальше:
 * flood + dedup + TTL (hop). Задержка ~5..15 мс/хоп, предел RC_MAX_HOPS.
 * Идея: Геннадий Веренич · Реализация: Muse */
#include <string.h>
#include <stdio.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "freertos/queue.h"
#include "esp_log.h"
#include "esp_wifi.h"
#include "esp_now.h"
#include "esp_mac.h"
#include "esp_netif.h"
#include "esp_random.h"
#include "esp_timer.h"
#include "nvs_flash.h"
#include "nvs.h"
#include "driver/gpio.h"
#include "esp_adc/adc_oneshot.h"
#include "rc_config.h"
#include "rc_protocol.h"
#include "rc_logic.h"
#if RC_ENABLE_LORA
#include "driver/spi_master.h"
#include "lora_sx127x.h"
#endif
#if RC_ENABLE_CB
#include "rc_cb.h"
#include "cb_radio.h"
#endif

static const char *TAG = "rc";
static uint32_t now_ms(void) { return (uint32_t)(esp_timer_get_time() / 1000); }

/* ---------- общее состояние ---------- */
static uint32_t s_pair_id = RC_DEFAULT_PAIR_ID;
static uint8_t  s_my_addr =
#if defined(RC_ROLE_TX)
    RC_ADDR_TX;
#elif defined(RC_ROLE_RX)
    RC_ADDR_RX;
#elif defined(RC_ROLE_BRIDGE_CB)
    RC_ADDR_BRIDGE0 + 1;
#else
    RC_ADDR_BRIDGE0;
#endif
static uint16_t s_seq;
static rc_dedup_t s_dedup;
static uint8_t s_peer_mac[6];       /* MAC второй стороны, узнаём из кадров */
static bool    s_peer_known;
static int8_t  s_last_rssi = -127;
static uint32_t s_rx_frames, s_rx_window_start, s_link_q = 0;

/* Очередь принятых кадров: колбэк ESP-NOW/опрос LoRa -> задача обработки.
 * В колбэке ничего тяжёлого не делаем. */
typedef struct {
    uint8_t data[RC_MAX_FRAME];
    uint8_t len;
    uint8_t src_mac[6];
    int8_t  rssi;
    uint8_t via_lora;   /* 0 = ESP-NOW, иначе номер LoRa-модуля + 1 */
    uint8_t via_cb;     /* 1 = пришёл по CB-мосту (уже переведён в полный кадр) */
    uint8_t cb_type;    /* RC_CB_* исходного CB-кадра, если via_cb */
    uint16_t cb_aux;    /* aux исходного CB-кадра (флаги/батарея) */
} rx_item_t;
static QueueHandle_t s_rx_q;

static const uint8_t BROADCAST[6] = {0xFF,0xFF,0xFF,0xFF,0xFF,0xFF};

static void espnow_add_peer(const uint8_t *mac)
{
    if (esp_now_is_peer_exist(mac)) return;
    esp_now_peer_info_t p = { .channel = RC_WIFI_CHANNEL, .encrypt = false };
    memcpy(p.peer_addr, mac, 6);
    esp_now_add_peer(&p);
}

static void espnow_send(const uint8_t *mac, const uint8_t *buf, size_t len)
{
    espnow_add_peer(mac);
    esp_now_send(mac, buf, len);
}

static void on_espnow_recv(const esp_now_recv_info_t *info, const uint8_t *data, int len)
{
    if (len <= 0 || len > RC_MAX_FRAME) return;
    rx_item_t it = { .len = (uint8_t)len, .via_lora = 0,
                     .rssi = info->rx_ctrl ? info->rx_ctrl->rssi : -127 };
    memcpy(it.data, data, len);
    memcpy(it.src_mac, info->src_addr, 6);
    xQueueSend(s_rx_q, &it, 0);   /* переполнена — кадр теряем, следующий через 20 мс */
}

#if RC_ENABLE_LORA
static lora_dev_t s_lora[RC_LORA_MODULES];
static rc_duty_t  s_lora_duty[RC_LORA_MODULES];
static uint8_t    s_lora_rr;      /* round-robin между модулями */

static void lora_send_frame(const uint8_t *buf, size_t len, int skip_module)
{
    uint32_t air = rc_lora_airtime_ms(RC_LORA_BW_HZ, RC_LORA_SF, RC_LORA_CR, (uint8_t)len);
    for (int i = 0; i < RC_LORA_MODULES; i++) {
        int m = RC_LORA_DUPLICATE ? i
                : (s_lora_rr + i) % RC_LORA_MODULES;
        if (m == skip_module || !s_lora[m].present) continue;
        if (!rc_duty_allow(&s_lora_duty[m], air, now_ms())) {
            ESP_LOGD(TAG, "LoRa%d: бюджет эфира исчерпан, кадр пропущен", m);
            if (!RC_LORA_DUPLICATE) continue;
            else continue;
        }
        lora_send(&s_lora[m], buf, (uint8_t)len, air + 500);
        if (!RC_LORA_DUPLICATE) { s_lora_rr = (uint8_t)((m + 1) % RC_LORA_MODULES); break; }
    }
}
#endif

/* Переслать кадр дальше по всем транспортам, кроме того, откуда пришёл.
 * Это и есть ретрансляция ESP32<->ESP32 и мост ESP-NOW<->LoRa. */
static void relay_frame(rc_frame_t *f, const rx_item_t *from)
{
    if (f->hop >= RC_MAX_HOPS) return;
    f->hop++;
    uint8_t buf[RC_MAX_FRAME];
    size_t n = rc_frame_encode(f, buf, sizeof(buf));
    if (!n) return;
    /* Пришёл по LoRa — обязательно в ESP-NOW; пришёл по ESP-NOW —
     * ретранслируем дальше (цепочка узлов), если relay включён. */
    if (from->via_lora != 0 || RC_RELAY_ENABLE)
        espnow_send(BROADCAST, buf, n);
#if RC_ENABLE_LORA
    /* В LoRa — только CONTROL с обрезанными каналами и телеметрию:
     * эфир дорогой. CONTROL пересобираем на RC_LORA_CHANNELS каналов. */
    int skip = from->via_lora ? from->via_lora - 1 : -1;
    if (f->type == RC_MSG_CONTROL) {
        uint16_t ch[RC_MAX_CHANNELS]; uint8_t cn = 0;
        if (rc_control_parse(f, ch, RC_MAX_CHANNELS, &cn)) {
            rc_frame_t lf;
            uint8_t take = cn < RC_LORA_CHANNELS ? cn : RC_LORA_CHANNELS;
            rc_control_build(&lf, f->pair_id, f->src, f->seq, ch, take);
            lf.dst = f->dst; lf.hop = f->hop;
            uint8_t lb[RC_MAX_FRAME];
            size_t ln = rc_frame_encode(&lf, lb, sizeof(lb));
            if (ln) lora_send_frame(lb, ln, skip);
        }
    } else {
        lora_send_frame(buf, n, skip);
    }
#endif
}

/* ---------- NVS: pair_id переживает перезагрузку ---------- */
static void pair_load(void)
{
    nvs_handle_t h;
    if (nvs_open("rc", NVS_READONLY, &h) == ESP_OK) {
        uint32_t v;
        if (nvs_get_u32(h, "pair", &v) == ESP_OK) s_pair_id = v;
        nvs_close(h);
    }
}
static void pair_save(uint32_t v)
{
    nvs_handle_t h;
    if (nvs_open("rc", NVS_READWRITE, &h) == ESP_OK) {
        nvs_set_u32(h, "pair", v);
        nvs_commit(h);
        nvs_close(h);
    }
    s_pair_id = v;
}

static bool bind_button_held(void)
{
    gpio_config_t c = { .pin_bit_mask = 1ULL << RC_BIND_BUTTON_GPIO,
                        .mode = GPIO_MODE_INPUT, .pull_up_en = GPIO_PULLUP_ENABLE };
    gpio_config(&c);
    return gpio_get_level(RC_BIND_BUTTON_GPIO) == 0;
}

/* ---------- передатчик ---------- */
#if defined(RC_ROLE_TX)
static uint16_t s_tx_ch[RC_MAX_CHANNELS];
static uint32_t s_last_tlm_ms;
static int8_t s_override[RC_MAX_CHANNELS];  /* -1 нет, 0 выкл, 1 вкл (команда по UART) */

static void tx_read_inputs(void)
{
    static uint32_t stable_since[RC_TX_INPUT_N];
    static int stable_level[RC_TX_INPUT_N];
    for (int i = 0; i < RC_TX_CHANNELS; i++) s_tx_ch[i] = RC_CH_MIN;
    for (int i = 0; i < RC_TX_INPUT_N && i < RC_TX_CHANNELS; i++) {
        int lvl = gpio_get_level(RC_TX_INPUT_GPIO[i]);
        if (lvl != stable_level[i]) { stable_level[i] = lvl; stable_since[i] = now_ms(); }
        /* Антидребезг: уровень признаём после RC_DEBOUNCE_MS стабильности;
         * до этого держим предыдущее значение канала. */
        static uint16_t held[RC_TX_INPUT_N];
        if (now_ms() - stable_since[i] >= RC_DEBOUNCE_MS) {
            bool on = (lvl == 0);                    /* замкнут на GND */
            if (RC_TX_INVERT_MASK & (1u << i)) on = !on;
            held[i] = on ? RC_CH_MAX : RC_CH_MIN;
        }
        s_tx_ch[i] = held[i] ? held[i] : RC_CH_MIN;
    }
}

static void tx_on_telemetry(const rc_frame_t *f)
{
    s_last_tlm_ms = now_ms();
    uint16_t batt; int8_t rssi; uint8_t q, st;
    char line[96]; int pos = 0;
    pos += snprintf(line + pos, sizeof(line) - pos, "TLM");
    if (rc_tlm_get_u16(f, RC_TLM_BATT_MV, &batt))
        pos += snprintf(line + pos, sizeof(line) - pos, " batt=%uмВ", batt);
    if (rc_tlm_get_i8(f, RC_TLM_RSSI_DBM, &rssi))
        pos += snprintf(line + pos, sizeof(line) - pos, " rssi_rx=%d", rssi);
    if (rc_tlm_get_u8(f, RC_TLM_LINK_Q, &q))
        pos += snprintf(line + pos, sizeof(line) - pos, " link=%u%%", q);
    if (rc_tlm_get_u8(f, RC_TLM_RX_STATE, &st))
        pos += snprintf(line + pos, sizeof(line) - pos, " state=%u", st);
    uint32_t inputs;
    if (rc_tlm_get_u32(f, RC_TLM_RX_INPUTS, &inputs))
        pos += snprintf(line + pos, sizeof(line) - pos, " inputs=0x%lx",
                        (unsigned long)inputs);
    ESP_LOGI(TAG, "%s", line);
    (void)pos;
}

/* Команды по USB/UART от ПК или базы «ПЕРИМЕТР»:
 *   SET <канал 1..32> <0|1>   принудительно вкл/выкл канал
 *   CLR <канал>               вернуть управление физическому входу
 *   CLRALL                    снять все принудительные */
static void tx_uart_task(void *arg)
{
    for (int i = 0; i < RC_MAX_CHANNELS; i++) s_override[i] = -1;
    char line[64];
    while (fgets(line, sizeof(line), stdin)) {
        int ch, val;
        if (sscanf(line, "SET %d %d", &ch, &val) == 2 && ch >= 1 && ch <= RC_MAX_CHANNELS)
            s_override[ch - 1] = val ? 1 : 0;
        else if (sscanf(line, "CLR %d", &ch) == 1 && ch >= 1 && ch <= RC_MAX_CHANNELS)
            s_override[ch - 1] = -1;
        else if (strncmp(line, "CLRALL", 6) == 0)
            for (int i = 0; i < RC_MAX_CHANNELS; i++) s_override[i] = -1;
        else
            continue;
        ESP_LOGI(TAG, "UART: %s", line);
    }
    vTaskDelete(NULL);
}

static void tx_task(void *arg)
{
    for (int i = 0; i < RC_TX_INPUT_N; i++) {
        gpio_config_t c = { .pin_bit_mask = 1ULL << RC_TX_INPUT_GPIO[i],
                            .mode = GPIO_MODE_INPUT, .pull_up_en = GPIO_PULLUP_ENABLE };
        gpio_config(&c);
    }
    bool bind_mode = bind_button_held();
    if (bind_mode) ESP_LOGW(TAG, "BIND: шлю привязку pair=0x%08lx", (unsigned long)s_pair_id);
    uint32_t bind_until = now_ms() + 10000;
    uint32_t last_lora_ms = 0;
    while (1) {
        uint32_t t = now_ms();
        if (bind_mode && t < bind_until) {
            rc_frame_t f = { .type = RC_MSG_BIND, .pair_id = s_pair_id,
                             .src = RC_ADDR_TX, .dst = RC_ADDR_BROADCAST,
                             .seq = s_seq++ };
            uint8_t buf[RC_MAX_FRAME];
            size_t n = rc_frame_encode(&f, buf, sizeof(buf));
            espnow_send(BROADCAST, buf, n);
#if RC_ENABLE_LORA
            lora_send_frame(buf, n, -1);
#endif
            vTaskDelay(pdMS_TO_TICKS(200));
            continue;
        }
        tx_read_inputs();
        for (int i = 0; i < RC_TX_CHANNELS; i++)
            if (s_override[i] >= 0)
                s_tx_ch[i] = s_override[i] ? RC_CH_MAX : RC_CH_MIN;
        rc_frame_t f;
        rc_control_build(&f, s_pair_id, RC_ADDR_TX, s_seq++, s_tx_ch, RC_TX_CHANNELS);
        uint8_t buf[RC_MAX_FRAME];
        size_t n = rc_frame_encode(&f, buf, sizeof(buf));
        espnow_send(s_peer_known ? s_peer_mac : BROADCAST, buf, n);
#if RC_ENABLE_LORA
        /* Прямая LoRa с передатчика: реже, каналов меньше, бюджет эфира. */
        if (t - last_lora_ms >= RC_LORA_CONTROL_MIN_MS) {
            last_lora_ms = t;
            rc_frame_t lf;
            rc_control_build(&lf, s_pair_id, RC_ADDR_TX, f.seq, s_tx_ch,
                             RC_LORA_CHANNELS < RC_TX_CHANNELS ? RC_LORA_CHANNELS : RC_TX_CHANNELS);
            uint8_t lb[RC_MAX_FRAME];
            size_t ln = rc_frame_encode(&lf, lb, sizeof(lb));
            if (ln) lora_send_frame(lb, ln, -1);
        }
#endif
        /* Светодиод: горит = телеметрия свежая (<1 с), мигает = нет связи */
        gpio_set_level(RC_LED_GPIO, (t - s_last_tlm_ms < RC_TLM_FRESH_MS) ? 1 : ((t / 250) % 2));
        vTaskDelay(pdMS_TO_TICKS(RC_CONTROL_PERIOD_MS));
    }
}
#endif /* TX */

/* ---------- приёмник ---------- */
#if defined(RC_ROLE_RX)
static rc_failsafe_t s_fs;
/* За CB-мостом кадры редкие (~0.53 с посылка): профиль HOLD ~10 с,
 * иначе RX дёргал бы выходы в preset между посылками. */
static const rc_failsafe_cfg_t FS_CFG =
#if RC_CB_PROFILE
    { RC_CB_HOLD_MS, RC_CB_FAILSAFE_MS, RC_CB_RECOVER_FRAMES };
#else
    { RC_HOLD_MS, RC_FAILSAFE_MS, RC_RECOVER_FRAMES };
#endif
static uint16_t s_rx_ch[RC_MAX_CHANNELS];
static uint16_t s_last_seq;
static bool s_seq_valid;
#if RC_RX_BATT_ENABLE
static adc_oneshot_unit_handle_t s_adc;
#endif

static void rx_apply_outputs(enum rc_link_state st)
{
    for (int i = 0; i < RC_RX_OUTPUT_N; i++) {
        bool on;
        if (st == RC_LINK_FAILSAFE || st == RC_LINK_NO_SIGNAL)
            on = (RC_FAILSAFE_MASK >> i) & 1u;
        else
            on = s_rx_ch[i] > RC_CH_NEUTRAL;
        bool level = on;
        if (RC_RX_ACTIVE_LOW_MASK & (1u << i)) level = !level;
        gpio_set_level(RC_RX_OUTPUT_GPIO[i], level);
    }
    gpio_set_level(RC_LED_GPIO, st == RC_LINK_OK ? 1 : ((now_ms() / 250) % 2));
}

static uint16_t rx_batt_mv(void)
{
#if RC_RX_BATT_ENABLE
    int raw = 0;
    if (s_adc && adc_oneshot_read(s_adc, RC_RX_BATT_ADC_CH, &raw) == ESP_OK)
        /* 12 бит, ~3.1 В полная шкала при 12 дБ (грубо, без калибровки) */
        return (uint16_t)((uint32_t)raw * 3100 / 4095 * RC_BATT_DIVIDER_X100 / 100);
#endif
    return 0;
}

static void rx_send_telemetry(void)
{
    rc_frame_t f = { .type = RC_MSG_TELEMETRY, .pair_id = s_pair_id,
                     .src = RC_ADDR_RX, .dst = RC_ADDR_TX, .seq = s_seq++ };
    if (RC_RX_BATT_ENABLE) rc_tlm_add_u16(&f, RC_TLM_BATT_MV, rx_batt_mv());
    rc_tlm_add_i8(&f, RC_TLM_RSSI_DBM, s_last_rssi);
    rc_tlm_add_u8(&f, RC_TLM_LINK_Q, (uint8_t)s_link_q);
    rc_tlm_add_u16(&f, RC_TLM_FAILSAFE_N, s_fs.failsafe_count);
    rc_tlm_add_u8(&f, RC_TLM_RX_STATE, (uint8_t)s_fs.state);
    rc_tlm_add_u32(&f, RC_TLM_UPTIME_S, now_ms() / 1000);
    uint32_t inputs = 0;
    for (int i = 0; i < RC_RX_INPUT_N; i++)
        if (gpio_get_level(RC_RX_INPUT_GPIO[i]) == 0) inputs |= 1u << i;
    rc_tlm_add_u32(&f, RC_TLM_RX_INPUTS, inputs);
    uint8_t buf[RC_MAX_FRAME];
    size_t n = rc_frame_encode(&f, buf, sizeof(buf));
    espnow_send(s_peer_known ? s_peer_mac : BROADCAST, buf, n);
#if RC_ENABLE_LORA
    lora_send_frame(buf, n, -1);   /* телеметрия и через LoRa тоже */
#endif
}

static void rx_task(void *arg)
{
    for (int i = 0; i < RC_RX_OUTPUT_N; i++) {
        gpio_config_t c = { .pin_bit_mask = 1ULL << RC_RX_OUTPUT_GPIO[i],
                            .mode = GPIO_MODE_OUTPUT };
        gpio_config(&c);
    }
    for (int i = 0; i < RC_RX_INPUT_N; i++) {
        gpio_config_t c = { .pin_bit_mask = 1ULL << RC_RX_INPUT_GPIO[i],
                            .mode = GPIO_MODE_INPUT, .pull_up_en = GPIO_PULLUP_ENABLE };
        gpio_config(&c);
    }
    for (int i = 0; i < RC_MAX_CHANNELS; i++) s_rx_ch[i] = RC_CH_MIN;
    rc_failsafe_init(&s_fs);
    rx_apply_outputs(RC_LINK_NO_SIGNAL);
#if RC_RX_BATT_ENABLE
    adc_oneshot_unit_init_cfg_t uc = { .unit_id = ADC_UNIT_1 };
    if (adc_oneshot_new_unit(&uc, &s_adc) == ESP_OK) {
        adc_oneshot_chan_cfg_t cc = { .atten = ADC_ATTEN_DB_12, .bitwidth = ADC_BITWIDTH_12 };
        adc_oneshot_config_channel(s_adc, RC_RX_BATT_ADC_CH, &cc);
    }
#endif
    uint32_t last_tlm = 0;
    while (1) {
        enum rc_link_state st = rc_failsafe_tick(&s_fs, &FS_CFG, now_ms());
        rx_apply_outputs(st);
        if (now_ms() - last_tlm >= RC_TELEMETRY_PERIOD_MS) {
            last_tlm = now_ms();
            rx_send_telemetry();
        }
        vTaskDelay(pdMS_TO_TICKS(10));
    }
}
#endif /* RX */

/* ---------- CB-мост: ESP-NOW <-> CB 27 МГц ----------
 * Два таких узла: один у TX, второй у RX (docs/07). ESP-NOW сторона
 * живёт на 50 Гц, CB посылка ~0.53 с, поэтому мост не пересылает
 * каждый кадр, а держит последнее состояние и шлёт по расписанию:
 * изменённая маска — срочно, до 3 повторов, пока не придёт ACK;
 * неизменная — refresh раз в RC_CB_REFRESH_MS, пока TX жив по
 * ESP-NOW (иначе дальний RX никогда не уйдёт в failsafe);
 * телеметрия обратно — при изменении входов срочно, иначе редко.
 * Полудуплекс: перед передачей слушаем канал, голос не перебиваем. */
#if RC_ENABLE_CB
#include "freertos/semphr.h"

typedef struct {
    /* управление TX -> RX */
    bool     have_control;
    uint16_t control_mask;
    uint16_t control_seq;
    uint32_t control_espnow_ms;   /* когда последний раз видели TX по ESP-NOW */
    uint32_t control_cb_send_ms;  /* когда последний раз слали в CB */
    int      repeats_left;        /* повторов изменённой маски до ACK */
    uint32_t next_repeat_ms;
    /* телеметрия RX -> TX */
    bool     have_tlm;
    uint16_t tlm_inputs;
    uint16_t tlm_batt_mv;
    uint16_t tlm_seq;
    uint32_t tlm_espnow_ms;
    uint32_t tlm_cb_send_ms;
    bool     tlm_urgent;          /* входы-датчики изменились */
    /* ACK на принятую по CB команду */
    bool     ack_pending;
    uint16_t ack_seq;
    uint32_t ack_due_ms;
    /* привязка через CB */
    bool     bind_pending;
    uint32_t bind_pair;
    uint16_t bind_seq;
} cb_bridge_state_t;

static cb_bridge_state_t s_cb;
static SemaphoreHandle_t s_cb_mutex;

static void cb_lock(void)   { xSemaphoreTake(s_cb_mutex, portMAX_DELAY); }
static void cb_unlock(void) { xSemaphoreGive(s_cb_mutex); }

/* Кадр с ESP-NOW: запомнить последнее состояние, слать будет планировщик. */
static void cb_bridge_capture_espnow(const rc_frame_t *f)
{
    cb_lock();
    if (f->type == RC_MSG_CONTROL && f->src == RC_ADDR_TX) {
        uint16_t ch[RC_MAX_CHANNELS];
        uint8_t n = 0;
        if (rc_control_parse(f, ch, RC_MAX_CHANNELS, &n)) {
            uint16_t mask = rc_cb_mask_from_channels(ch, n);
            if (!s_cb.have_control || mask != s_cb.control_mask) {
                s_cb.repeats_left = RC_CB_REPEATS;   /* изменилась — срочно и с ACK */
                s_cb.next_repeat_ms = now_ms();
            }
            s_cb.have_control = true;
            s_cb.control_mask = mask;
            s_cb.control_seq = f->seq;
            s_cb.control_espnow_ms = now_ms();
        }
    } else if (f->type == RC_MSG_TELEMETRY && f->src == RC_ADDR_RX) {
        rc_cb_frame_t cb;
        if (rc_cb_from_telemetry(f, &cb)) {
            if (s_cb.have_tlm && cb.mask != s_cb.tlm_inputs) s_cb.tlm_urgent = true;
            s_cb.have_tlm = true;
            s_cb.tlm_inputs = cb.mask;
            s_cb.tlm_batt_mv = cb.aux;
            s_cb.tlm_seq = cb.seq;
            s_cb.tlm_espnow_ms = now_ms();
        }
    } else if (f->type == RC_MSG_BIND) {
        s_cb.bind_pending = true;
        s_cb.bind_pair = f->pair_id;
        s_cb.bind_seq = f->seq;
    }
    cb_unlock();
}

/* Кадр с CB: отдать в ESP-NOW своей стороне и учесть ACK/запрос ACK.
 * Обратно в CB его не шлём: dedup у второго моста и так отрежет круг,
 * но эфир CB дорогой, лишних посылок не делаем. */
static void cb_bridge_on_cb_frame(const rc_frame_t *f, const rx_item_t *it)
{
    uint8_t buf[RC_MAX_FRAME];
    size_t n = rc_frame_encode(f, buf, sizeof(buf));
    if (n) espnow_send(BROADCAST, buf, n);
    cb_lock();
    if (it->cb_type == RC_CB_ACK && s_cb.repeats_left > 0 &&
        f->seq == s_cb.control_seq) {
        s_cb.repeats_left = 0;                    /* доставлено, повторы не нужны */
        ESP_LOGI(TAG, "CB ACK seq=%u: команда доставлена", f->seq);
    }
    if (it->cb_type == RC_CB_CONTROL && (it->cb_aux & RC_CB_FLAG_ACK_REQ)) {
        s_cb.ack_pending = true;
        s_cb.ack_seq = f->seq;
        s_cb.ack_due_ms = now_ms() + RC_CB_ACK_DELAY_MS;
    }
    cb_unlock();
}

/* CB-кадр из эфира -> полный кадр проекта -> общая очередь обработки. */
static void cb_on_radio_frame(const rc_cb_frame_t *cb, void *user)
{
    (void)user;
    rc_frame_t f;
    bool ok = false;
    if (cb->type == RC_CB_CONTROL) {
        ok = rc_cb_to_control(cb, &f);
    } else if (cb->type == RC_CB_TELEMETRY || cb->type == RC_CB_ACK) {
        ok = rc_cb_to_telemetry(cb, &f);
    } else {   /* BIND / HEARTBEAT: полей хватает как есть */
        memset(&f, 0, sizeof(f));
        f.type = (cb->type == RC_CB_BIND) ? RC_MSG_BIND : RC_MSG_HEARTBEAT;
        f.pair_id = cb->pair_id;
        f.src = cb->src;
        f.dst = RC_ADDR_BROADCAST;
        f.seq = cb->seq;
        ok = true;
    }
    if (!ok) return;
    rx_item_t it = { .via_cb = 1, .cb_type = cb->type, .cb_aux = cb->aux,
                     .rssi = -127 };
    it.len = (uint8_t)rc_frame_encode(&f, it.data, sizeof(it.data));
    if (it.len) xQueueSend(s_rx_q, &it, 0);
}

/* Послать CB-кадр, послушав канал перед передачей. Голос в эфире
 * не перебиваем, но и не ждём вечно: после RC_CB_MAX_DEFER_MS
 * шлём всё равно и честно пишем в лог. */
static void cb_send_listen_first(const rc_cb_frame_t *f)
{
    uint32_t waited = 0;
    while (cb_radio_channel_busy() && waited < RC_CB_MAX_DEFER_MS) {
        uint32_t pause = 200 + esp_random() % 500;
        vTaskDelay(pdMS_TO_TICKS(pause));
        waited += pause;
    }
    if (waited >= RC_CB_MAX_DEFER_MS)
        ESP_LOGW(TAG, "CB канал занят %lu мс, шлю всё равно", (unsigned long)waited);
    ESP_LOGI(TAG, "CB TX type=%u seq=%u mask=0x%04x rms=%lu",
             f->type, f->seq, f->mask, (unsigned long)cb_radio_level_rms());
    cb_radio_send(f);
}

static void cb_bridge_task(void *arg)
{
    while (1) {
        uint32_t t = now_ms();
        rc_cb_frame_t out;
        bool send = false;
        int kind = 0;   /* 1=ACK 2=control 3=tlm 4=bind: что обновить после */
        cb_lock();
        if (s_cb.ack_pending && t >= s_cb.ack_due_ms) {
            memset(&out, 0, sizeof(out));
            out.type = RC_CB_ACK;
            out.pair_id = s_pair_id;
            out.src = RC_ADDR_RX;
            out.seq = s_cb.ack_seq;
            out.mask = s_cb.have_tlm ? s_cb.tlm_inputs : 0;
            out.aux = s_cb.have_tlm ? s_cb.tlm_batt_mv : 0;
            s_cb.ack_pending = false;
            send = true; kind = 1;
        } else if (s_cb.bind_pending) {
            memset(&out, 0, sizeof(out));
            out.type = RC_CB_BIND;
            out.pair_id = s_cb.bind_pair;
            out.src = RC_ADDR_TX;
            out.seq = s_cb.bind_seq;
            s_cb.bind_pending = false;
            send = true; kind = 4;
        } else if (s_cb.have_control &&
                   t - s_cb.control_espnow_ms < RC_CB_SOURCE_FRESH_MS &&
                   ((s_cb.repeats_left > 0 && t >= s_cb.next_repeat_ms) ||
                    t - s_cb.control_cb_send_ms >= RC_CB_REFRESH_MS)) {
            memset(&out, 0, sizeof(out));
            out.type = RC_CB_CONTROL;
            out.pair_id = s_pair_id;
            out.src = RC_ADDR_TX;
            out.seq = s_cb.control_seq;
            out.mask = s_cb.control_mask;
            out.aux = s_cb.repeats_left > 0 ? RC_CB_FLAG_ACK_REQ : 0;
            send = true; kind = 2;
        } else if (s_cb.have_tlm &&
                   t - s_cb.tlm_espnow_ms < RC_CB_SOURCE_FRESH_MS &&
                   (s_cb.tlm_urgent ||
                    t - s_cb.tlm_cb_send_ms >= RC_CB_TLM_PERIOD_MS)) {
            memset(&out, 0, sizeof(out));
            out.type = RC_CB_TELEMETRY;
            out.pair_id = s_pair_id;
            out.src = RC_ADDR_RX;
            out.seq = s_cb.tlm_seq;
            out.mask = s_cb.tlm_inputs;
            out.aux = s_cb.tlm_batt_mv;
            send = true; kind = 3;
        }
        cb_unlock();

        if (!send) {
            vTaskDelay(pdMS_TO_TICKS(50));
            continue;
        }
        cb_send_listen_first(&out);
        cb_lock();
        if (kind == 2) {
            s_cb.control_cb_send_ms = now_ms();
            if (s_cb.repeats_left > 0) {
                s_cb.repeats_left--;
                s_cb.next_repeat_ms = now_ms() + RC_CB_REPEAT_GAP_MS;
            }
        } else if (kind == 3) {
            s_cb.tlm_cb_send_ms = now_ms();
            s_cb.tlm_urgent = false;
        }
        cb_unlock();
    }
}

static void cb_bridge_init(void)
{
    s_cb_mutex = xSemaphoreCreateMutex();
    if (cb_radio_init(cb_on_radio_frame, NULL))
        xTaskCreate(cb_bridge_task, "cb_bridge", 6144, NULL, 5, NULL);
    else
        ESP_LOGE(TAG, "CB-радио не завелось: мост работает только ретранслятором ESP-NOW");
}
#endif /* RC_ENABLE_CB */

/* ---------- обработка принятых кадров (все роли) ---------- */
static void process_frame(const rx_item_t *it)
{
    rc_frame_t f;
    if (!rc_frame_decode(it->data, it->len, &f)) return;
    bool bind_accept = false;
#if defined(RC_ROLE_RX)
    bind_accept = bind_button_held();
#endif
#if RC_ENABLE_CB
    /* Мост пропускает BIND чужой пары: привязка через CB иначе невозможна.
     * Примет её только RX с зажатой кнопкой BOOT, как и по ESP-NOW. */
    (void)bind_accept;   /* мосту BIND чужой пары пропускаем, примет RX с кнопкой */
    if (f.pair_id != s_pair_id && f.type != RC_MSG_BIND) return;
#else
    if (f.pair_id != s_pair_id && !(f.type == RC_MSG_BIND && bind_accept)) return;
#endif
    if (f.src == s_my_addr) return;               /* свой кадр по кругу */
    s_last_rssi = it->rssi;
    s_rx_frames++;
    if (now_ms() - s_rx_window_start >= 1000) {   /* грубое качество линка */
        uint32_t expect = 1000 / RC_CONTROL_PERIOD_MS;
        s_link_q = s_rx_frames * 100 / (expect ? expect : 1);
        if (s_link_q > 100) s_link_q = 100;
        s_rx_frames = 0;
        s_rx_window_start = now_ms();
    }
    bool dup = rc_dedup_seen(&s_dedup, &f);

    if (f.type == RC_MSG_BIND) {
#if defined(RC_ROLE_RX)
        if (bind_accept) {
            pair_save(f.pair_id);
            memcpy(s_peer_mac, it->src_mac, 6);
            s_peer_known = true;
            ESP_LOGW(TAG, "BIND принят: pair=0x%08lx", (unsigned long)s_pair_id);
        }
#endif
        if (!dup) {
#if RC_ENABLE_CB
            if (it->via_cb) cb_bridge_on_cb_frame(&f, it);
            else cb_bridge_capture_espnow(&f);
            if (!it->via_cb) relay_frame(&f, it);
#else
            relay_frame(&f, it);
#endif
        }
        return;
    }

    /* Запоминаем MAC второй стороны для адресной отправки. */
    if ((f.src == RC_ADDR_TX || f.src == RC_ADDR_RX) && it->via_lora == 0 && !it->via_cb) {
        memcpy(s_peer_mac, it->src_mac, 6);
        s_peer_known = true;
    }

    if (!dup) {
#if defined(RC_ROLE_RX)
        if (f.type == RC_MSG_CONTROL && f.src == RC_ADDR_TX) {
            /* Свежесть: старый кадр, дошедший длинным путём, не применяем. */
            if (!s_seq_valid || rc_seq_newer(f.seq, s_last_seq) || f.seq == s_last_seq) {
                uint8_t n = 0;
                if (rc_control_parse(&f, s_rx_ch, RC_MAX_CHANNELS, &n)) {
                    s_last_seq = f.seq;
                    s_seq_valid = true;
                    rc_failsafe_on_frame(&s_fs, &FS_CFG, now_ms());
                }
            }
        }
#endif
#if defined(RC_ROLE_TX)
        if (f.type == RC_MSG_TELEMETRY && f.src == RC_ADDR_RX) tx_on_telemetry(&f);
#endif
        /* Ретрансляция: мост и relay всегда; TX/RX — если включён relay,
         * чтобы цепочка ESP32 тянула дальность. Свой адресованный нам
         * CONTROL приёмник дальше не гонит (он конечная точка), а вот
         * телеметрию и чужие кадры — гонит. */
        bool mine_final =
#if defined(RC_ROLE_RX)
            (f.type == RC_MSG_CONTROL);
#elif defined(RC_ROLE_TX)
            (f.type == RC_MSG_TELEMETRY);
#else
            false;
#endif
#if RC_ENABLE_CB
        if (it->via_cb) {
            cb_bridge_on_cb_frame(&f, it);   /* CB -> ESP-NOW, обратно в CB не гоним */
        } else {
            cb_bridge_capture_espnow(&f);    /* ESP-NOW -> планировщик CB */
            if (!mine_final && RC_RELAY_ENABLE) {
                vTaskDelay(pdMS_TO_TICKS(esp_random() % 5));
                relay_frame(&f, it);
            }
        }
#else
        if (!mine_final && RC_RELAY_ENABLE) {
            /* Лёгкий джиттер против синхронных повторов соседних узлов */
            vTaskDelay(pdMS_TO_TICKS(esp_random() % 5));
            relay_frame(&f, it);
        }
#endif
    }
}

static void rx_dispatch_task(void *arg)
{
    rx_item_t it;
    while (1) {
        if (xQueueReceive(s_rx_q, &it, portMAX_DELAY) == pdTRUE)
            process_frame(&it);
    }
}

#if RC_ENABLE_LORA
static void lora_poll_task(void *arg)
{
    while (1) {
        for (int m = 0; m < RC_LORA_MODULES; m++) {
            rx_item_t it = { .via_lora = (uint8_t)(m + 1) };
            it.len = lora_poll_rx(&s_lora[m], it.data, sizeof(it.data));
            if (it.len) {
                it.rssi = s_lora[m].last_rssi;
                memset(it.src_mac, 0, 6);
                xQueueSend(s_rx_q, &it, 0);
            }
        }
        vTaskDelay(pdMS_TO_TICKS(5));
    }
}
#endif

void app_main(void)
{
    ESP_LOGI(TAG, "роль=%s пара=0x%08lx канал WiFi=%d relay=%d lora=%d",
#if defined(RC_ROLE_TX)
             "TX",
#elif defined(RC_ROLE_RX)
             "RX",
#elif defined(RC_ROLE_BRIDGE)
             "BRIDGE",
#elif defined(RC_ROLE_BRIDGE_CB)
             "BRIDGE_CB",
#else
             "RELAY",
#endif
             (unsigned long)s_pair_id, RC_WIFI_CHANNEL, RC_RELAY_ENABLE, RC_ENABLE_LORA);
    ESP_ERROR_CHECK(nvs_flash_init());
    pair_load();
    rc_dedup_init(&s_dedup);
    s_rx_q = xQueueCreate(16, sizeof(rx_item_t));
    gpio_config_t led = { .pin_bit_mask = 1ULL << RC_LED_GPIO, .mode = GPIO_MODE_OUTPUT };
    gpio_config(&led);

    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());
    wifi_init_config_t wc = WIFI_INIT_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_wifi_init(&wc));
    ESP_ERROR_CHECK(esp_wifi_set_storage(WIFI_STORAGE_RAM));
    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));
    ESP_ERROR_CHECK(esp_wifi_start());
    ESP_ERROR_CHECK(esp_wifi_set_channel(RC_WIFI_CHANNEL, WIFI_SECOND_CHAN_NONE));
    esp_wifi_set_max_tx_power(RC_WIFI_TX_POWER_QDBM);
    /* ESP-NOW без ассоциации: энергосбережение WiFi мешает приёму */
    esp_wifi_set_ps(WIFI_PS_NONE);
    ESP_ERROR_CHECK(esp_now_init());
    ESP_ERROR_CHECK(esp_now_register_recv_cb(on_espnow_recv));
    espnow_add_peer(BROADCAST);

#if RC_ENABLE_LORA
    spi_bus_config_t bus = { .mosi_io_num = RC_LORA_MOSI, .miso_io_num = RC_LORA_MISO,
                             .sclk_io_num = RC_LORA_SCK, .quadwp_io_num = -1,
                             .quadhd_io_num = -1 };
    ESP_ERROR_CHECK(spi_bus_initialize(SPI2_HOST, &bus, SPI_DMA_DISABLED));
    for (int m = 0; m < RC_LORA_MODULES; m++) {
        /* Модули можно разнести по частоте: m * 200 кГц вверх от базовой —
         * тогда round-robin реально даёт частотное разнесение. */
        lora_init(&s_lora[m], SPI2_HOST, RC_LORA_CS[m], RC_LORA_RST[m], RC_LORA_DIO0[m],
                  RC_LORA_FREQ_HZ + (uint32_t)m * 200000, RC_LORA_BW_HZ,
                  RC_LORA_SF, RC_LORA_CR, RC_LORA_TX_DBM);
        rc_duty_init(&s_lora_duty[m], 3600000, RC_LORA_DUTY_PERMILLE, now_ms());
    }
    xTaskCreate(lora_poll_task, "lora_poll", 4096, NULL, 6, NULL);
#endif

#if RC_ENABLE_CB
    cb_bridge_init();
#endif
    xTaskCreate(rx_dispatch_task, "rx_disp", 6144, NULL, 7, NULL);
#if defined(RC_ROLE_TX)
    xTaskCreate(tx_task, "tx", 6144, NULL, 5, NULL);
    xTaskCreate(tx_uart_task, "tx_uart", 4096, NULL, 4, NULL);
#elif defined(RC_ROLE_RX)
    xTaskCreate(rx_task, "rx", 6144, NULL, 5, NULL);
#else
    /* Мост/relay: только пересылка, светодиод = живость */
    while (1) {
        gpio_set_level(RC_LED_GPIO, (now_ms() / 500) % 2);
        vTaskDelay(pdMS_TO_TICKS(100));
    }
#endif
}
