/* Общая логика «Кирпича»: нормы культур, алерты, точка росы, pH.
 * Чистый C без ESP-IDF: этот же код гоняется хост-тестами на компьютере. */
#ifndef KIRPICH_LOGIC_H
#define KIRPICH_LOGIC_H

#include <stdbool.h>
#include <stdint.h>

typedef enum {
    CULTURE_CUCUMBER = 0,   /* огурцы */
    CULTURE_STRAWBERRY = 1, /* клубника */
    CULTURE_COUNT
} culture_t;

typedef struct {
    const char *name_ru;    /* имя для Telegram */
    float ph_min, ph_max;   /* норма pH почвы */
    float moist_min, moist_max; /* норма влажности почвы, относительные % */
    float temp_min, temp_max;   /* норма температуры, °C */
} culture_norm_t;

/* Нормы прототипа из ТЗ. Влажность относительная, после калибровки
 * сухой/мокрый под конкретную почву, не абсолютные лабораторные %. */
static const culture_norm_t CULTURE_NORMS[CULTURE_COUNT] = {
    { "Огурцы",   6.0f, 6.8f, 70.0f, 85.0f, 20.0f, 28.0f },
    { "Клубника", 5.5f, 6.5f, 65.0f, 75.0f, 18.0f, 25.0f },
};

/* Флаги наличия датчиков: отсутствующий датчик помечается флагом,
 * а не роняет весь пакет. Пакет уходит с тем, что есть. */
#define MEAS_VALID_MOISTURE  (1u << 0)  /* влажность почвы */
#define MEAS_VALID_SOIL_TEMP (1u << 1)  /* температура почвы DS18B20 */
#define MEAS_VALID_AIR       (1u << 2)  /* воздух SHT31: температура и влажность */
#define MEAS_VALID_BATTERY   (1u << 3)  /* батарея через делитель */

/* Маяк базы для поиска канала: база шлёт его broadcast на канале
 * роутера, кирпич сканирует каналы, находит маяк и узнаёт канал
 * и MAC базы. Ручная настройка роутера и вписывание MAC не нужны. */
#define BAZA_BEACON_MAGIC 0x4B495250u  /* "KIRP" */
typedef struct {
    uint32_t magic;
    uint8_t  channel;   /* канал Wi-Fi базы, он же канал ESP-NOW */
    uint8_t  reserved[3];
} baza_beacon_t;

/* Одно измерение кирпича. ph_valid=false, пока pH не прислал pH-врач:
 * стеклянный электрод навсегда в землю не ставим. valid_mask — какие
 * датчики реально ответили, остальные поля не смотреть. */
typedef struct {
    uint8_t  brick_id;
    uint32_t seq;           /* порядковый номер, для досылки из буфера */
    float soil_moist_pct;   /* относительная влажность почвы 0..100 */
    float soil_temp_c;
    float air_temp_c;
    float air_rh_pct;
    float battery_v;
    bool  ph_valid;
    float ph;
    uint8_t valid_mask;     /* MEAS_VALID_* по каждому датчику */
} measurement_t;

typedef enum {
    ALERT_GREEN = 0,  /* в норме, молчим */
    ALERT_YELLOW = 1, /* близко к границе, одно сообщение в день */
    ALERT_RED = 2     /* за нормой или опасность, сразу */
} alert_level_t;

typedef enum {
    ALERT_NONE = 0,
    ALERT_FROST,      /* заморозок: воздух ниже +2 */
    ALERT_HEAT,       /* перегрев: воздух выше +35 */
    ALERT_DRY,        /* сухо: влажность ниже нормы на 10 и больше */
    ALERT_OVERWATER,  /* перелив: влажность выше 90 долго */
    ALERT_PH_LOW,
    ALERT_PH_HIGH,
    ALERT_MOIST_LOW,
    ALERT_MOIST_HIGH,
    ALERT_TEMP_LOW,
    ALERT_TEMP_HIGH,
    ALERT_DEW_RISK,   /* точка росы близко: риск грибка */
    ALERT_KIND_COUNT
} alert_kind_t;

typedef struct {
    alert_level_t level;
    alert_kind_t  kind;
    float value;      /* фактическое значение */
    float norm_min;
    float norm_max;
} alert_t;

/* Состояние антиспама по одному кирпичу. Время в секундах (монотонное). */
typedef struct {
    uint32_t last_red_at[ALERT_KIND_COUNT];
    uint32_t last_yellow_day;       /* номер дня последнего жёлтого */
    uint32_t overwater_since;       /* с какого времени влажность > 90, 0 = нет */
} alert_state_t;

/* Точка росы по формуле Магнуса. Возвращает °C. */
float dew_point_c(float air_temp_c, float air_rh_pct);

/* Оценка одного измерения. overwater_hold_s — сколько секунд влажность
 * уже держится выше 90 (считает вызывающий по состоянию). */
alert_t evaluate_measurement(culture_t culture, const measurement_t *m,
                             uint32_t overwater_hold_s);

/* Антиспам: красный не чаще раза в 12 часов по одному виду, жёлтый раз
 * в сутки, зелёный никогда. Возвращает true, если сообщение слать. */
bool alert_should_send(alert_state_t *st, const alert_t *a, uint32_t now_s);

/* Калибровка pH-врача в две точки: сырые значения АЦП/милливольты
 * в буферах pH 4.01 и 7.00. Пересчёт с температурной компенсацией
 * наклона электрода к температуре раствора. */
typedef struct {
    float raw_at_ph401;
    float raw_at_ph700;
    float cal_temp_c;   /* температура при калибровке */
    bool  valid;
} ph_cal_t;

float ph_from_raw(const ph_cal_t *cal, float raw, float solution_temp_c);

/* Фильтр выбросов: значение вне физически возможного диапазона
 * отбрасывается, в Telegram мусор не летит. */
bool measurement_plausible(const measurement_t *m);

#endif
