#ifndef LOGFMT_H
#define LOGFMT_H
#include <stdint.h>
#include <stdbool.h>
/* Единый формат лога для всех источников.
 * Строка: t_ms,TYPE,поля...*CRC16\r\n
 * CRC16-CCITT (полином 0x1021) считается по всей строке до '*'.
 * Настоящий CRC, а не XOR: ловит перестановки и пакетные ошибки.
 * Программа на ноутбуке битые строки отбрасывает и считает. */
uint16_t Log_Crc16(const char *s, uint32_t len);
/* Собрать строку с CRC в буфер, вернуть длину. fmt - без \r\n и без *CRC */
int Log_Format(char *out, uint32_t out_size, const char *fmt, ...);
/* Отправить готовую строку в USB CDC (и в SD, если включена) */
void Log_Emit(const char *line, int len);
void Log_Event(const char *fmt, ...); /* служебное событие с меткой времени */
#endif
