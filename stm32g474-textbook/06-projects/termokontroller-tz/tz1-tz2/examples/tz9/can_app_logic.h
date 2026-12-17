#ifndef TZ9_CAN_APP_LOGIC_H
#define TZ9_CAN_APP_LOGIC_H
#include <stdbool.h>
#include <stdint.h>

/* ТЗ-9: прикладной протокол поверх классического CAN, чистая логика.
   CAN сам даёт CRC кадра, ACK и арбитраж; CRC16 приложения сюда не кладём.
   Свежесть и повторы закрывают counter, период и timeout. Все числа LE.

   DATA (0x100 master / 0x101 slave), DLC=8:
     temp_x10 i16, setpoint_x10 i16, heater_pct u8, fan_pct u8,
     status u8, counter u8.
   CMD (0x200), DLC=4: cmd u8, value_x10 i16, counter u8.
   HEARTBEAT (0x7FF), DLC=4: node_id u8, status u8, counter u8, reserved=0.
   ID задают тип сообщения и приоритет: меньше ID — выше приоритет.
   Команда 0x200 поэтому НИЖЕ приоритетом, чем данные 0x100/0x101;
   аварийную команду в реальном проекте выносят в меньший ID осознанно. */

#define CAN_ID_MASTER_DATA 0x100U
#define CAN_ID_SLAVE_DATA  0x101U
#define CAN_ID_CMD         0x200U
#define CAN_ID_HEARTBEAT   0x7FFU

typedef enum {
    CAN_STATUS_STOP = 0,
    CAN_STATUS_RUN = 1,
    CAN_STATUS_FAULT = 2
} can_status_t;

typedef enum {
    CAN_CMD_STOP = 1,
    CAN_CMD_START = 2,
    CAN_CMD_SET_SETPOINT = 3
} can_cmd_t;

typedef struct {
    int16_t temp_x10;
    int16_t setpoint_x10;
    uint8_t heater_pct;
    uint8_t fan_pct;
    can_status_t status;
    uint8_t counter;
} can_data_t;

typedef struct {
    can_cmd_t cmd;
    int16_t value_x10; /* только для SET_SETPOINT, иначе 0 */
    uint8_t counter;
} can_command_t;

typedef struct {
    bool seen;
    uint8_t last_counter;
    uint32_t last_rx_ms;
    uint32_t lost_frames; /* оценка по разрывам counter */
} can_freshness_t;

bool can_encode_data(const can_data_t *in, uint8_t out[8]);
bool can_decode_data(const uint8_t *data, uint8_t dlc, can_data_t *out);
bool can_encode_command(const can_command_t *in, uint8_t out[4]);
bool can_decode_command(const uint8_t *data, uint8_t dlc, can_command_t *out);

/* Учёт свежести: первый кадр и дубли counter не считаются потерями.
   online: кадр был и возраст не больше timeout_ms (переполнение ms учтено). */
void can_freshness_rx(can_freshness_t *f, uint8_t counter, uint32_t now_ms);
bool can_freshness_online(const can_freshness_t *f, uint32_t now_ms,
                          uint32_t timeout_ms);

/* Bit timing FDCAN: rate = kernel / (prescaler*(1+seg1+seg2)).
   seg1/seg2 — значения HAL NominalTimeSeg1/2 (число TQ), не регистровые -1.
   Возвращает false, если деление не точное: округлять скорость нельзя. */
bool can_bit_timing(uint32_t kernel_hz, uint32_t prescaler,
                    uint32_t seg1, uint32_t seg2,
                    uint32_t *rate_hz, uint32_t *sample_permille);
#endif
