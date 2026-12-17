#include "modbus_rtu.h"
#include <assert.h>
#include <string.h>

static size_t frame(uint8_t *buf, const uint8_t *body, size_t len) {
    memcpy(buf, body, len);
    uint16_t crc = modbus_crc16(buf, len);
    buf[len++] = (uint8_t)crc;
    buf[len++] = (uint8_t)(crc >> 8);
    return len;
}
static bool run(modbus_t *s, const uint8_t *body, size_t len,
                uint8_t *resp, size_t *resp_len, mb_events_t *ev) {
    uint8_t req[64];
    size_t n = frame(req, body, len);
    return modbus_process_frame(s, req, n, resp, 64, resp_len, ev);
}

int main(void) {
    /* Известный вектор CRC: 01 03 0000 000A -> C5 CD на проводе. */
    const uint8_t known[] = {0x01,0x03,0x00,0x00,0x00,0x0A};
    assert(modbus_crc16(known, sizeof(known)) == 0xCDC5U);

    modbus_t s; uint8_t resp[64]; size_t rn = 0; mb_events_t ev;
    assert(modbus_init(&s, 1, 550));
    assert(!modbus_init(&s, 0, 550));
    assert(modbus_init(&s, 1, 550));
    mb_telemetry_t t = {-50, 450, 0, MB_FAULT_NTC2}; /* -5.0 C */
    modbus_update_telemetry(&s, &t);

    /* 0x03: все регистры, signed температура как FFCE. */
    const uint8_t read_all[] = {1,0x03,0,0,0,8};
    assert(run(&s, read_all, sizeof(read_all), resp, &rn, &ev));
    assert(rn == 21U && resp[2] == 16U && resp[3] == 0xFFU && resp[4] == 0xCEU);
    assert(resp[5] == 0x02U && resp[6] == 0x26U); /* setpoint 550 */

    /* 0x06: setpoint 600, эхо и событие сохранения. */
    const uint8_t write_sp[] = {1,0x06,0,1,0x02,0x58};
    assert(run(&s, write_sp, sizeof(write_sp), resp, &rn, &ev));
    assert(rn == 8U && ev.command_changed && ev.setpoint_changed);
    assert(s.regs[MB_REG_SETPOINT_X10] == 600U && s.command_generation == 1U);

    /* Запись в RO и вне диапазона: exception 02/03, состояние прежнее. */
    const uint8_t write_ro[] = {1,0x06,0,0,0,1};
    assert(run(&s, write_ro, sizeof(write_ro), resp, &rn, &ev));
    assert(resp[1] == 0x86U && resp[2] == 0x02U);
    const uint8_t write_bad[] = {1,0x06,0,1,0x03,0xE8}; /* 100.0 C */
    assert(run(&s, write_bad, sizeof(write_bad), resp, &rn, &ev));
    assert(resp[1] == 0x86U && resp[2] == 0x03U);
    assert(s.regs[MB_REG_SETPOINT_X10] == 600U);

    /* 0x10 атомарно: mode=1, man_heat=500, man_fan=0 одной транзакцией. */
    const uint8_t write_manual[] = {1,0x10,0,5,0,3,6, 0,1, 0x01,0xF4, 0,0};
    assert(run(&s, write_manual, sizeof(write_manual), resp, &rn, &ev));
    assert(ev.manual_changed && s.regs[MB_REG_MODE] == 1U);
    assert(s.regs[MB_REG_MAN_HEATER] == 500U);

    /* Нагреватель+вентилятор одновременно и битый хвост 0x10: ничего не меняется. */
    const uint8_t write_both[] = {1,0x10,0,6,0,2,4, 0x01,0xF4, 0x01,0xF4};
    assert(run(&s, write_both, sizeof(write_both), resp, &rn, &ev));
    assert(resp[1] == 0x90U && resp[2] == 0x03U);
    assert(s.regs[MB_REG_MAN_HEATER] == 500U && s.regs[MB_REG_MAN_FAN] == 0U);
    const uint8_t write_tail[] = {1,0x10,0,1,0,5,10,
        0x02,0xBC, 0,0, 0,0, 0,0, 0,0}; /* setpoint 700, затем RO */
    assert(run(&s, write_tail, sizeof(write_tail), resp, &rn, &ev));
    assert(resp[2] == 0x02U && s.regs[MB_REG_SETPOINT_X10] == 600U);

    /* Broadcast write применяется без ответа; broadcast read тоже молчит. */
    const uint8_t bc_write[] = {0,0x06,0,1,0x02,0xBC}; /* 700 */
    assert(!run(&s, bc_write, sizeof(bc_write), resp, &rn, &ev));
    assert(rn == 0U && s.regs[MB_REG_SETPOINT_X10] == 700U);
    const uint8_t bc_read[] = {0,0x03,0,0,0,1};
    assert(!run(&s, bc_read, sizeof(bc_read), resp, &rn, &ev) && rn == 0U);

    /* Чужой адрес, битый CRC и неизвестная функция. */
    const uint8_t other[] = {2,0x03,0,0,0,1};
    assert(!run(&s, other, sizeof(other), resp, &rn, &ev));
    uint8_t req[16]; size_t n = frame(req, read_all, sizeof(read_all));
    req[n - 1U] ^= 0xFFU;
    assert(!modbus_process_frame(&s, req, n, resp, sizeof(resp), &rn, &ev));
    const uint8_t unknown[] = {1,0x11,0,0};
    assert(run(&s, unknown, sizeof(unknown), resp, &rn, &ev));
    assert(resp[1] == 0x91U && resp[2] == 0x01U);

    /* Тайминги: 9600 8N1 и фиксированные выше 19200. */
    mb_timing_t tm;
    assert(modbus_timing(9600, 10, &tm));
    assert(tm.t15_us == 1563U && tm.t35_us == 3646U);
    assert(modbus_timing(115200, 10, &tm));
    assert(tm.t15_us == 750U && tm.t35_us == 1750U);
    assert(!modbus_timing(0, 10, &tm));
    return 0;
}
