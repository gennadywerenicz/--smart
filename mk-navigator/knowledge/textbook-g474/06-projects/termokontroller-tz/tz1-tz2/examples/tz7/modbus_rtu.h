#ifndef TZ7_MODBUS_RTU_H
#define TZ7_MODBUS_RTU_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

/* ТЗ-7: чистая логика Modbus RTU slave, без HAL/UART/RS485.
   Транспортный слой обязан передать сюда только целый кадр после тишины
   t3.5 и отправить ответ после t3.5, переключая DE по TC, не по TXE.
   Регистры на проводе всегда 16-битные big-endian; signed значения
   передаются битовым образом int16_t. */

#define MB_REG_TEMP_X10        0U /* int16, 0.1 C, RO */
#define MB_REG_SETPOINT_X10    1U /* int16, 0.1 C, RW 30.0..80.0 */
#define MB_REG_HEATER_PERMILLE 2U /* uint16, 0..1000, RO */
#define MB_REG_FAN_PERMILLE    3U /* uint16, 0..1000, RO */
#define MB_REG_FAULT           4U /* enum, RO */
#define MB_REG_MODE            5U /* 0 auto, 1 manual request, RW */
#define MB_REG_MAN_HEATER      6U /* uint16, 0..1000, RW */
#define MB_REG_MAN_FAN         7U /* uint16, 0..1000, RW */
#define MB_REG_COUNT           8U

#define MB_SETPOINT_MIN_X10 300
#define MB_SETPOINT_MAX_X10 800
#define MB_PERMILLE_MAX     1000U

typedef enum {
    MB_FAULT_NONE = 0,
    MB_FAULT_NTC1 = 1,
    MB_FAULT_NTC2 = 2,
    MB_FAULT_BOTH = 3,
    MB_FAULT_DISAGREE = 4
} mb_fault_t;

typedef struct {
    int16_t temp_x10;
    uint16_t heater_permille;
    uint16_t fan_permille;
    mb_fault_t fault;
} mb_telemetry_t;

typedef struct {
    uint8_t slave_addr;          /* 1..247; 0 на проводе = broadcast */
    uint16_t regs[MB_REG_COUNT]; /* командные регистры + снимок телеметрии */
    uint32_t command_generation; /* растёт только при успешной записи */
} modbus_t;

typedef struct {
    bool command_changed;
    bool setpoint_changed; /* приложение решает, сохранять ли в NVS/Flash */
    bool manual_changed;   /* приложение запускает/продлевает manual timeout */
} mb_events_t;

typedef struct {
    uint32_t t15_us;
    uint32_t t35_us;
} mb_timing_t;

bool modbus_init(modbus_t *s, uint8_t slave_addr, int16_t setpoint_x10);
void modbus_update_telemetry(modbus_t *s, const mb_telemetry_t *t);
uint16_t modbus_crc16(const uint8_t *data, size_t len);

/* Возвращает true, если response готов к отправке. Broadcast, чужой адрес,
   битый CRC и обрезанный кадр ответа не дают. Запись применяется атомарно:
   сначала проверяются все адреса и значения, потом меняется состояние. */
bool modbus_process_frame(modbus_t *s, const uint8_t *req, size_t req_len,
                          uint8_t *resp, size_t resp_cap, size_t *resp_len,
                          mb_events_t *events);

/* bits_per_char обычно 10 для 8N1 и 11 для 8E1/8O1/8N2. Выше 19200 бод
   спецификация RTU задаёт фиксированные 750/1750 мкс. */
bool modbus_timing(uint32_t baud, uint8_t bits_per_char, mb_timing_t *out);
#endif
