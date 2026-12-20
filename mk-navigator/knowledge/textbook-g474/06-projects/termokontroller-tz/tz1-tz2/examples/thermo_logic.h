#ifndef THERMO_LOGIC_H
#define THERMO_LOGIC_H
#include <stdbool.h>
#include <stdint.h>
/* Чистая логика ТЗ-1…ТЗ-3. Температура — десятые градуса C: 600 = 60.0 C. */
typedef struct { uint16_t adc; int16_t temp_x10; } ntc_point_t;
typedef struct {
    int16_t on_x10, off_x10;
    uint8_t fault_bad_needed, fault_good_needed;
    uint16_t ema_alpha_q15; /* 0..32768 */
} tz1_cfg_t;
typedef struct {
    bool fan_on, fault, filter_ready, manual_active;
    uint8_t bad_count, good_count;
    int32_t temp_filt_x100; /* сотые градуса: EMA не залипает у порога */
    uint32_t manual_until_ms;
} tz1_t;
typedef struct {
    int16_t start_x10, full_x10;
    uint16_t min_permille;       /* минимум уже вращающегося вентилятора */
    uint16_t start_permille;     /* скважность стартового импульса, 0 = min */
    uint16_t start_kick_ms;      /* длительность импульса, если start > target */
    uint16_t ramp_up_permille_per_s;
    uint16_t ramp_down_permille_per_s;
    uint16_t fault_ramp_permille_per_s; /* 0 = аварийный подъём без рампы */
} tz2_cfg_t;
typedef struct {
    uint16_t duty_permille;      /* округлённый выход для CCR/лога */
    uint32_t duty_milli_permille;/* точное состояние: 1000000 = 1000 промилле */
    uint16_t kick_remaining_ms;
} tz2_t;

/* EMA y += (x-y)/K. Состояние хранится в Q8 (значение*256), чтобы малые
   разницы не застревали в целочисленном делении. Единицы x и out задаёт
   вызывающий код, например сотые градуса. */
typedef struct { bool ready; int64_t y_q8; } ema_i32_t;
bool ema_i32_step(ema_i32_t *s, int32_t x, uint16_t k, int32_t *out);

/* Та же EMA в масштабе x16 (Q4): состояние y_x16 хранит остаток, выход
   округляется к ближайшей единице входа, половина — от нуля. Состояние и
   разница signed: отрицательные температуры допустимы. Вход, который после
   x16 не влезает в int32_t, отклоняется без изменения состояния. */
typedef struct { bool ready; int32_t y_x16; } ema_q4_t;
bool ema_q4_step(ema_q4_t *s, int32_t x, uint16_t k, int32_t *out);

/* Блочное среднее кодов ADC: count — степень двойки 1..256, сумма в uint32_t,
   результат (sum + округление) >> shift, shift 0..8. Например count=16,
   shift=2 даёт шкалу примерно 14 бит для 12-битного ADC, shift=4 — обычное
   среднее в исходной шкале. */
bool oversample_sum_shift_u16(const uint16_t *samples, uint32_t count,
                              uint8_t shift, uint32_t *out);

typedef struct { int32_t x, y; } interp_point_t;
/* Кусочно-линейная шкала: x строго возрастает, экстраполяции нет.
   y может возрастать или убывать. Результат округляется к ближайшему,
   половина — от нуля. Произведение считается в int64_t. */
bool interp_piecewise_i32(int32_t x, const interp_point_t *points,
                          uint32_t count, int32_t *out_y);
bool ntc_temp_x10(uint16_t adc, const ntc_point_t *table, uint32_t count,
                  int16_t *out_x10);
void tz1_init(tz1_t *s);
void tz1_manual_test(tz1_t *s, uint32_t now_ms, uint32_t duration_ms);
/* valid=false: обрыв/КЗ/вне таблицы. Возвращает требуемое состояние вентилятора. */
bool tz1_step(tz1_t *s, const tz1_cfg_t *cfg, bool valid, int16_t temp_x10,
              uint32_t now_ms);
uint16_t tz2_target_permille(const tz2_cfg_t *cfg, int16_t temp_x10,
                             bool fault, bool manual);
/* Линейный slew-rate, а не EMA diff/K: шаг пропорционален dt и заданной
   скорости в промилле/с. Разгон, торможение и аварийный подъём разделены.
   При fault цель принудительно 1000; fault_ramp=0 означает сразу 1000.
   Старт из нуля не ползёт через нерабочие малые скважности: сначала
   start_permille (или min_permille), при необходимости с выдержкой kick. */
uint16_t tz2_ramp_step(tz2_t *s, const tz2_cfg_t *cfg, uint16_t target,
                       bool fault, uint32_t dt_ms);
/* CCR для PWM mode 1: период равен ARR+1 тиков, поэтому 1000 промилле даёт
   CCR=ARR+1, а не ARR. Результат округляется к ближайшему тику. */
uint32_t tz2_ccr_from_permille(uint32_t arr, uint16_t duty_permille);

/* ТЗ-3: два NTC. У каждого своя таблица и поправка offset: одинаковый код ADC
   на разных делителях/датчиках не обязан означать одинаковую температуру. */
typedef enum {
    TZ3_COMBINE_MAX = 0,      /* защита: горячая точка не усредняется вниз */
    TZ3_COMBINE_AVERAGE,      /* только соизмеримые/симметричные точки */
    TZ3_COMBINE_WEIGHTED      /* веса тепловой важности, сумма нормируется */
} tz3_combine_mode_t;

typedef struct {
    const ntc_point_t *table[2];
    uint32_t table_count[2];
    int16_t offset_x10[2];          /* индивидуальная калибровочная поправка */
    uint16_t weight_permille[2];    /* только для TZ3_COMBINE_WEIGHTED */
    tz3_combine_mode_t combine_mode;
    int16_t disagreement_warn_x10;  /* выше: сразу максимум, не тихое среднее */
    int16_t disagreement_clear_x10; /* ниже: можно снимать диагностику */
    uint8_t fault_bad_needed;       /* плохих замеров подряд до FAULT датчика */
    uint8_t fault_good_needed;      /* хороших подряд до восстановления */
    uint8_t disagreement_bad_needed;
    uint8_t disagreement_good_needed;
    uint16_t ema_alpha_q15;         /* 0..32768, отдельно применяется к каждому */
    int16_t max_jump_x10;           /* 0 = проверка скачка выключена */
} tz3_cfg_t;

typedef struct {
    bool fault;
    bool filter_ready;
    uint8_t bad_count;
    uint8_t good_count;
    int32_t temp_filt_x100;
    int32_t last_temp_x10;
} tz3_sensor_t;

typedef struct {
    tz3_sensor_t sensor[2];
    bool disagreement;
    uint8_t disagreement_bad_count;
    uint8_t disagreement_good_count;
} tz3_t;

typedef struct {
    bool control_valid;       /* есть температура для обычной карты ШИМ */
    int16_t control_temp_x10;
    bool protective_100;      /* нет достоверного датчика: вентилятор 100% */
    bool degraded;            /* управление только по одному датчику */
    bool fault_both;          /* FAULT зафиксирован у обоих */
    bool disagreement;        /* расхождение подтверждено счётчиком */
    bool disagreement_now;    /* в этом цикле разница выше порога */
    bool config_error;
    bool sensor_usable[2];
    bool sensor_fault[2];
    int16_t sensor_temp_x10[2]; /* фильтрованные, действительны при usable */
} tz3_out_t;

void tz3_init(tz3_t *s);
/* adc[0] и adc[1] — снимок одного scan-цикла в порядке каналов. Плохой замер
   не идёт в EMA своего датчика. Один usable: деградация на нём. Ни одного:
   protective_100. Расхождение выше порога сразу переводит объединение на
   максимум, даже если режим задан средним/взвешенным. */
bool tz3_step(tz3_t *s, const tz3_cfg_t *cfg, const uint16_t adc[2],
              tz3_out_t *out);
#endif
