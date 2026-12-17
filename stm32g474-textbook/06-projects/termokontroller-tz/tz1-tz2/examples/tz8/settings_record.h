#ifndef TZ8_SETTINGS_RECORD_H
#define TZ8_SETTINGS_RECORD_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

/* ТЗ-8: запись настроек как явный wire/storage format, не образ C-struct.
   Все числа little-endian. Запись ровно 32 байта = 4 doubleword G474:
     0  magic "TZS1"        4  version u16=1       6  length u16=32
     8  generation u32     12  setpoint_x10 i16  14  reserved u16=0
    16  kp_x1000 i32      20  ki_x1000 i32     24  kd_x1000 i32
    28  crc32 первых 28 байт
   Коэффициенты в тех же единицах, что pid.h ТЗ-4. Диапазоны ниже —
   проектные пределы этого термоконтроллера, не универсальные нормы PID. */

#define SETTINGS_RECORD_SIZE 32U
#define SETTINGS_VERSION 1U
#define SETTINGS_SETPOINT_MIN_X10 300
#define SETTINGS_SETPOINT_MAX_X10 800
#define SETTINGS_KP_MAX_X1000 200000
#define SETTINGS_KI_MAX_X1000 50000
#define SETTINGS_KD_MAX_X1000 100000

typedef struct {
    uint32_t generation;
    int16_t setpoint_x10;
    int32_t kp_x1000;
    int32_t ki_x1000;
    int32_t kd_x1000;
} settings_t;

uint32_t settings_crc32(const uint8_t *data, size_t len);
bool settings_validate(const settings_t *s);
bool settings_encode(const settings_t *s, uint8_t out[SETTINGS_RECORD_SIZE]);
bool settings_decode(const uint8_t in[SETTINGS_RECORD_SIZE], settings_t *out);

/* Выбор из двух копий на разных страницах. Возвращает 0/1 или -1, если
   валидных нет. Поколение сравнивается серийно и переживает переполнение. */
int settings_select_newest(const uint8_t a[SETTINGS_RECORD_SIZE],
                           const uint8_t b[SETTINGS_RECORD_SIZE],
                           settings_t *out);
#endif
