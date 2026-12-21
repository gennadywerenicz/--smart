/* ВСЕ настройки проекта в одном месте: пины, каналы, тайминги, радио.
 * Меняй здесь, а не по коду. Значения по умолчанию — безопасный минимум:
 * два ESP32-C3 по ESP-NOW без LoRa, с телеметрией обратно.
 * Идея: Геннадий Веренич · Реализация: Muse */
#pragma once
#include <stdint.h>
#include <stdbool.h>
#include "rc_logic.h"

/* Роли (задаются в CMakeLists каждого проекта, не здесь):
 * RC_ROLE_TX, RC_ROLE_RX, RC_ROLE_BRIDGE, RC_ROLE_RELAY, RC_ROLE_BRIDGE_CB */

/* --- Пара и привязка --- */
#define RC_DEFAULT_PAIR_ID   0x52430001u  /* смени на свой или привяжи кнопкой */
#define RC_BIND_BUTTON_GPIO  9            /* C3: BOOT-кнопка devkit; S3: тоже BOOT */
#define RC_BIND_HOLD_MS      3000         /* держать при включении = режим bind */

/* --- Каналы --- */
#define RC_TX_CHANNELS       16   /* каналов в кадре (протокол до 32); входов меньше — остальные 1000 */
#define RC_CONTROL_PERIOD_MS 20   /* 50 Гц по ESP-NOW */
#define RC_TELEMETRY_PERIOD_MS 200 /* 5 Гц телеметрия RX->TX (обязательна) */

/* --- Failsafe приёмника --- */
#define RC_HOLD_MS           250   /* держать последние значения */
#define RC_FAILSAFE_MS       1000  /* дальше — preset ниже */
#define RC_RECOVER_FRAMES    3     /* кадров подряд для возврата в OK */
/* Каналы дискретные: 1000 = выкл, 2000 = вкл (протокол при этом умеет
 * и промежуточные значения — задел под аналог/сервы, в минимуме не надо).
 * Preset при failsafe: бит N = состояние канала N+1 при потере связи.
 * По умолчанию всё выключено. Подстрой под свою нагрузку! */
#define RC_FAILSAFE_MASK 0x00000000u

/* --- ESP-NOW (2.4 ГГц) --- */
#define RC_WIFI_CHANNEL      1     /* 1, 6 или 11; TX/RX/мосты — один канал! */
#define RC_WIFI_TX_POWER_QDBM 78   /* 78 = 19.5 дБм (макс. чипа); шаг 0.25 дБм */
/* Ретрансляция между ESP32: любой узел с RC_RELAY_ENABLE=1 пересылает
 * чужие кадры своей пары дальше (flood + dedup + TTL hop). Так цепочка
 * C3/S3 узлов тянет дальность без LoRa. Цена: +~5..15 мс на хоп и эфир
 * занят повторами — предел RC_MAX_HOPS, дальше кадр умирает. */
#ifndef RC_RELAY_ENABLE
#define RC_RELAY_ENABLE      1
#endif
#define RC_MAX_HOPS          4     /* максимум ретрансляций одного кадра */

/* --- LoRa (мост и, опционально, напрямую на TX/RX) --- */
#ifndef RC_ENABLE_LORA
#define RC_ENABLE_LORA       0     /* bridge-lora ставит 1 в своём CMakeLists */
#endif
#define RC_LORA_FREQ_HZ      868100000u /* 868.1 МГц; сверь правила РБ, см. docs/04 */
#define RC_LORA_BW_HZ        125000
#define RC_LORA_SF           7     /* 7=быстрее/ближе, 10..12=дальше/медленнее */
#define RC_LORA_CR           1     /* 1 = 4/5 */
#define RC_LORA_TX_DBM       14    /* мощность модуля; выше — только если разрешено */
#define RC_LORA_DUTY_PERMILLE 10   /* 10 = 1% эфирного времени (консервативно) */
#define RC_LORA_CHANNELS     8     /* каналов в LoRa-кадре: меньше = короче эфир */
#define RC_LORA_CONTROL_MIN_MS 200 /* не чаще, даже если бюджет позволяет */
#define RC_LORA_MODULES      1     /* сколько LoRa-модулей на мосту: 1..4 */
/* 1 = дублировать кадр во все модули (надёжность, эфир xN),
 * 0 = по очереди round-robin (эфир тот же, модули на разных частотах/антеннах) */
#define RC_LORA_DUPLICATE    0

/* Пины LoRa (SPI общий, CS/RST/DIO0 у каждого модуля свои).
 * Массивы на 4 модуля; используются первые RC_LORA_MODULES. */
#if defined(CONFIG_IDF_TARGET_ESP32S3)
  #define RC_LORA_SCK  12
  #define RC_LORA_MISO 13
  #define RC_LORA_MOSI 11
  static const int RC_LORA_CS[4]   = {10, 14, 21, 47};
  static const int RC_LORA_RST[4]  = {9,  15, 38, 48};
  static const int RC_LORA_DIO0[4] = {8,  16, 39, 40};
#else /* ESP32-C3 */
  #define RC_LORA_SCK  4
  #define RC_LORA_MISO 5
  #define RC_LORA_MOSI 6
  static const int RC_LORA_CS[4]   = {7, 10, 20, 21};
  static const int RC_LORA_RST[4]  = {3, 1,  0,  2};
  static const int RC_LORA_DIO0[4] = {18, 19, -1, -1}; /* 3/4-й модуль: опросом */
#endif

/* --- CB-мост 27 МГц (bridge-cb, docs/07) ---
 * Заводская CB-станция на каждом конце моста, её ВЧ-часть не трогаем:
 * C3 жмёт PTT через оптопару и гонит тоны AFSK 1200 бод в микрофонный
 * вход, слушает выход динамика/наушников через АЦП. Посылка ~0.53 с,
 * поэтому темпы и failsafe у CB свои, не как у ESP-NOW. */
#ifndef RC_ENABLE_CB
#define RC_ENABLE_CB         0     /* bridge-cb ставит 1 в своём CMakeLists */
#endif
/* Профиль CB для TX/RX за мостом (tx-c3-cb / rx-c3-cb ставят 1):
 * RX держит выходы дольше, TX дольше считает телеметрию свежей. */
#ifndef RC_CB_PROFILE
#define RC_CB_PROFILE        0
#endif
#define RC_CB_HOLD_MS        10000 /* держать последние значения ~10 с */
#define RC_CB_FAILSAFE_MS    15000 /* дальше — preset RC_FAILSAFE_MASK */
#define RC_CB_RECOVER_FRAMES 2     /* валидных CB-кадров для возврата в OK */
#define RC_TLM_FRESH_MS      (RC_CB_PROFILE ? 15000 : 1000) /* светодиод TX */

#define RC_CB_PREAMBLE_MS    250   /* преамбула AFSK: шумодав должен проснуться */
#define RC_CB_PTT_LEAD_MS    100   /* PTT нажат, тонов ещё нет: передатчик встал */
#define RC_CB_PTT_TAIL_MS    50    /* тоны кончились, PTT ещё держим */
#define RC_CB_REPEATS        3     /* повторов изменённой команды до ACK */
#define RC_CB_REPEAT_GAP_MS  700   /* пауза между повторами (слушаем ACK) */
#define RC_CB_REFRESH_MS     4000  /* повтор неизменной маски: живость для RX */
#define RC_CB_TLM_PERIOD_MS  10000 /* телеметрия через CB, если входы не менялись */
#define RC_CB_SOURCE_FRESH_MS 3000 /* источник по ESP-NOW молчит дольше — не шлём */
#define RC_CB_ACK_DELAY_MS   300   /* пауза перед ACK: собрать свежую телеметрию RX */
#define RC_CB_MAX_DEFER_MS   20000 /* канал занят голосом дольше — шлём всё равно */
/* Порог «канал занят» по RMS звука с выхода станции, в отсчётах АЦП (12 бит).
 * Подбирается на стенде: шумодав закрыт — тишина заметно ниже порога,
 * голос/тоны — заметно выше. Слишком низкий порог = мост вечно ждёт. */
#define RC_CB_BUSY_RMS_RAW   100
#define RC_CB_PTT_ACTIVE_HIGH 1    /* 1: GPIO=1 включает оптопару PTT */

/* Пины CB-моста. Звук TX — LEDC-тон через RC-фильтр и делитель в
 * микрофонный вход; звук RX — АЦП со смещением в полпитания, docs/07. */
#if defined(CONFIG_IDF_TARGET_ESP32S3)
  #define RC_CB_PTT_GPIO       21
  #define RC_CB_AUDIO_TX_GPIO  14
  #define RC_CB_AUDIO_ADC_CH   0   /* GPIO1 */
#else /* ESP32-C3 */
  #define RC_CB_PTT_GPIO       10
  #define RC_CB_AUDIO_TX_GPIO  7
  #define RC_CB_AUDIO_ADC_CH   0   /* GPIO0 */
#endif

/* --- Передатчик: дискретные входы ---
 * Кнопка/тумблер/контакт на GND, подтяжка вверх внутри чипа.
 * Замкнут = канал 2000 (вкл), разомкнут = 1000 (выкл).
 * RC_TX_INVERT_MASK: бит N инвертирует канал N+1 (нормально замкнутые контакты). */
#if defined(CONFIG_IDF_TARGET_ESP32S3)
  static const int RC_TX_INPUT_GPIO[16] =
      {4,5,6,7,15,16,17,18,8,9,10,11,12,13,14,21};
  #define RC_TX_INPUT_N 16
  #define RC_LED_GPIO 48
#else /* ESP32-C3: страппинги 2/8/9 входами не трогаем (9 = bind-кнопка) */
  static const int RC_TX_INPUT_GPIO[8] = {0,1,3,4,5,6,7,10};
  #define RC_TX_INPUT_N 8
  #define RC_LED_GPIO 8
#endif
#define RC_TX_INVERT_MASK 0x00000000u
#define RC_DEBOUNCE_MS 20   /* антидребезг входов */

/* --- Приёмник: дискретные выходы ---
 * Канал > 1500 = выход включён. Уровень включения задаёт
 * RC_RX_ACTIVE_LOW_MASK (бит N: канал N+1 включается нулём —
 * для релейных модулей с активным низким уровнем).
 * Ток пина малый: реле/мощную нагрузку — только через транзистор/
 * релейный модуль, см. docs/02. */
#if defined(CONFIG_IDF_TARGET_ESP32S3)
  static const int RC_RX_OUTPUT_GPIO[16] =
      {4,5,6,7,15,16,17,18,8,9,10,11,12,13,14,21};
  #define RC_RX_OUTPUT_N 16
#else
  static const int RC_RX_OUTPUT_GPIO[8] = {0,1,3,4,5,6,7,10};
  #define RC_RX_OUTPUT_N 8
#endif
#define RC_RX_ACTIVE_LOW_MASK 0x00000000u

/* Дискретные входы-датчики приёмника (PIR, геркон, концевик):
 * состояние уходит в телеметрии маской RC_TLM_RX_INPUTS.
 * Замкнут на GND = бит 1. */
#if defined(CONFIG_IDF_TARGET_ESP32S3)
  static const int RC_RX_INPUT_GPIO[4] = {38, 39, 40, 41};
  #define RC_RX_INPUT_N 4
#else
  static const int RC_RX_INPUT_GPIO[2] = {20, 21};  /* UART0: лог по USB-JTAG */
  #define RC_RX_INPUT_N 2
#endif

/* Телеметрия батареи RX (опционально): делитель Vbat--[100к]--+--[27к]--GND
 * на АЦП-пин. Нет делителя — поставь 0, телеметрия пойдёт без батареи. */
#define RC_RX_BATT_ENABLE 1
#if defined(CONFIG_IDF_TARGET_ESP32S3)
  #define RC_RX_BATT_ADC_CH 0   /* GPIO1, выходами не занят */
#else
  #define RC_RX_BATT_ADC_CH 2   /* GPIO2 (страппинг: делитель не должен тянуть его вниз при старте) */
#endif
#define RC_BATT_DIVIDER_X100 470  /* (100+27)/27 = 4.70 */
