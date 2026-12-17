#ifndef RS485_MODBUS_H
#define RS485_MODBUS_H
#include <stdbool.h>
/* RS485 + Modbus RTU мастер. Изолированный трансивер,
 * терминатор 120 Ом отключаемый перемычкой на плате.
 * Опрос по списку в rs485_modbus.c, ответы пишутся в общий лог.
 * Пассивное слушание: принятые чужие кадры тоже попадают в лог. */
void Rs485_Init(void);
void Rs485_Process(void);
#endif
