/* Сторона МК: приём кадра COBS+CRC16, SET, ACK, телеметрия.
 * Идея: Геннадий Веренич · Реализация: Muse
 * Фрагмент, не прошивка: uart_send_bytes() и apply_channel() даёт проект.
 * Тот же кадр, что pc_link.py: [ver][type][seq u16 LE][len][payload][crc16 LE],
 * на проводе COBS + разделитель 0x00. Проверка на хосте:
 *   gcc -DMCU_FRAME_TEST mcu_frame.c -o /tmp/mcu_frame && /tmp/mcu_frame
 */
#include <stdint.h>   /* uint8_t/uint16_t: ширина типа названа явно */
#include <stddef.h>   /* size_t */
#include <string.h>   /* memcpy/memset */

#define FRAME_VER     1u     /* версия формата */
#define T_SET         0x10u  /* команда SET: канал u8 + значение u16 LE */
#define T_GET         0x11u  /* команда GET */
#define T_TELEM       0x20u  /* телеметрия МК -> ПК */
#define T_ACK         0x80u  /* подтверждение, seq = seq команды */
#define T_NACK        0x81u  /* отказ с кодом причины */
#define MAX_PAYLOAD   200u   /* предел payload, проверяем до записи */

/* Проект даёт эти две функции: отправить байты в UART/RS485/сокет
 * (для RS485 DE выключить по TC, не по TXE) и применить канал. */
extern void link_send_bytes(const uint8_t *buf, size_t len);
extern void apply_channel(uint8_t channel, uint16_t value);

static uint16_t crc16_modbus(const uint8_t *data, size_t len)
{
    uint16_t crc = 0xFFFFu;              /* init по Modbus */
    for (size_t i = 0; i < len; i++) {   /* каждый байт */
        crc ^= data[i];
        for (int bit = 0; bit < 8; bit++)
            crc = (crc & 1u) ? (uint16_t)((crc >> 1) ^ 0xA001u)
                             : (uint16_t)(crc >> 1);
    }
    return crc;                          /* "123456789" -> 0x4B37 */
}

/* COBS-кодировка в out, возвращает длину с разделителем 0x00.
 * out должен вмещать len + len/254 + 2 байт. */
static size_t cobs_encode(const uint8_t *in, size_t len, uint8_t *out)
{
    size_t out_i = 0, code_i = 0;        /* позиция записи и служебного байта */
    uint8_t code = 1;                    /* длина текущего блока + 1 */
    out[out_i++] = 0;                    /* место под служебный байт */
    for (size_t i = 0; i < len; i++) {
        if (in[i] == 0) {                /* ноль закрывает блок */
            out[code_i] = code;
            code_i = out_i;
            out[out_i++] = 0;
            code = 1;
        } else {
            out[out_i++] = in[i];
            if (++code == 0xFFu) {       /* блок 254 байта полон */
                out[code_i] = code;
                code_i = out_i;
                out[out_i++] = 0;
                code = 1;
            }
        }
    }
    out[code_i] = code;
    out[out_i++] = 0;                    /* разделитель кадра */
    return out_i;
}

/* COBS-декодировка на месте, in без разделителя. 0 = битый кадр. */
static size_t cobs_decode(uint8_t *buf, size_t len)
{
    size_t read_i = 0, write_i = 0;      /* чтение и запись в одном буфере */
    while (read_i < len) {
        uint8_t code = buf[read_i++];    /* счётчик блока */
        if (code == 0 || read_i + code - 1 > len)
            return 0;                    /* блок выходит за кадр - мусор */
        for (uint8_t k = 1; k < code; k++)
            buf[write_i++] = buf[read_i++];
        if (code < 0xFFu && read_i < len)
            buf[write_i++] = 0;          /* здесь в исходнике был ноль */
    }
    return write_i;
}

static void send_frame(uint8_t type, uint16_t seq,
                       const uint8_t *payload, uint8_t len)
{
    uint8_t body[5 + MAX_PAYLOAD + 2];   /* заголовок + payload + CRC */
    uint8_t wire[sizeof body + 4];       /* COBS накладные + разделитель */
    body[0] = FRAME_VER;
    body[1] = type;
    body[2] = (uint8_t)(seq & 0xFFu);    /* seq младшим байтом вперёд (LE) */
    body[3] = (uint8_t)(seq >> 8);
    body[4] = len;
    memcpy(body + 5, payload, len);
    uint16_t crc = crc16_modbus(body, 5u + len);
    body[5 + len] = (uint8_t)(crc & 0xFFu);
    body[6 + len] = (uint8_t)(crc >> 8);
    link_send_bytes(wire, cobs_encode(body, 7u + len, wire));
}

void send_telemetry(uint16_t seq, int16_t temp_x100, uint8_t relay,
                    uint32_t uptime_s)
{
    uint8_t p[7];                        /* payload телеметрии, договор с ПК */
    p[0] = (uint8_t)((uint16_t)temp_x100 & 0xFFu);   /* i16 LE */
    p[1] = (uint8_t)((uint16_t)temp_x100 >> 8);
    p[2] = relay;
    p[3] = (uint8_t)(uptime_s & 0xFFu);              /* u32 LE */
    p[4] = (uint8_t)(uptime_s >> 8);
    p[5] = (uint8_t)(uptime_s >> 16);
    p[6] = (uint8_t)(uptime_s >> 24);
    send_frame(T_TELEM, seq, p, sizeof p);
}

/* Приёмник: байты из прерывания/DMA/сокета скармливать сюда по одному
 * или кусками. Состояние - конечный автомат накопления до разделителя. */
static uint8_t  rx_buf[MAX_PAYLOAD + 16];
static size_t   rx_len;
static uint16_t last_cmd_seq;
static int      have_last_seq;           /* dedup повторов команд */

static void handle_frame(uint8_t *buf, size_t len)
{
    size_t n = cobs_decode(buf, len);
    if (n < 7)
        return;                          /* короче минимума - молча мимо */
    uint8_t ver = buf[0], type = buf[1];
    uint16_t seq = (uint16_t)(buf[2] | (buf[3] << 8));
    uint8_t plen = buf[4];
    if (ver != FRAME_VER || plen != n - 7 || plen > MAX_PAYLOAD)
        return;
    uint16_t crc_wire = (uint16_t)(buf[n - 2] | (buf[n - 1] << 8));
    if (crc_wire != crc16_modbus(buf, n - 2))
        return;                          /* битый CRC: молчание, не NACK */
    const uint8_t *payload = buf + 5;
    uint8_t code = 0;                    /* код результата для ACK/NACK */
    if (type == T_SET && plen == 3) {
        uint8_t channel = payload[0];
        uint16_t value = (uint16_t)(payload[1] | (payload[2] << 8));
        if (!have_last_seq || seq != last_cmd_seq) {
            apply_channel(channel, value);   /* выполнить один раз */
            last_cmd_seq = seq;
            have_last_seq = 1;
        } /* повтор с тем же seq: ACK ещё раз, действие не повторять */
        send_frame(T_ACK, seq, &code, 1);
    } else if (type == T_GET) {
        send_frame(T_ACK, seq, &code, 1);
    } else {
        code = 1;                        /* не поддерживаю */
        send_frame(T_NACK, seq, &code, 1);
    }
}

void link_rx_bytes(const uint8_t *data, size_t len)
{
    for (size_t i = 0; i < len; i++) {
        if (data[i] == 0) {              /* разделитель: кадр собран */
            if (rx_len > 0)
                handle_frame(rx_buf, rx_len);
            rx_len = 0;
        } else if (rx_len < sizeof rx_buf) {
            rx_buf[rx_len++] = data[i];
        } else {
            rx_len = 0;                  /* нет разделителя слишком долго */
        }
    }
}

#ifdef MCU_FRAME_TEST
#include <stdio.h>
#include <assert.h>
static uint8_t sent[512]; static size_t sent_len;
static uint8_t applied_ch; static uint16_t applied_val; static int applied_n;
void link_send_bytes(const uint8_t *buf, size_t len)
{ memcpy(sent + sent_len, buf, len); sent_len += len; }
void apply_channel(uint8_t ch, uint16_t v)
{ applied_ch = ch; applied_val = v; applied_n++; }
int main(void)
{
    assert(crc16_modbus((const uint8_t *)"123456789", 9) == 0x4B37u);
    /* SET seq=42 канал=1 значение=100, байты с провода из pc_link.py */
    const uint8_t wire[] = {0x04,0x01,0x10,0x2A,0x04,0x03,0x01,0x64,0x03,0xEC,0x88,0x00};
    link_rx_bytes(wire, sizeof wire);
    assert(applied_n == 1 && applied_ch == 1 && applied_val == 100);
    link_rx_bytes(wire, sizeof wire);    /* повтор: dedup, второй раз не выполнять */
    assert(applied_n == 1);
    assert(sent_len > 0);                /* ACK ушёл дважды */
    printf("mcu_frame test OK\n");
    return 0;
}
#endif
