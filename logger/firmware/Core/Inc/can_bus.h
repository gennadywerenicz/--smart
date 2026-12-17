#ifndef CAN_BUS_H
#define CAN_BUS_H
#include <stdint.h>
#include <stdbool.h>
/* Три FDCAN. Механизм безопасности:
 * - старт всегда в bus monitoring (listen-only): контроллер
 *   физически не передает и даже не подтверждает кадры;
 * - передача разрешается только DiagMode, и только на одной
 *   диагностической шине, и только при поднятом EN трансивера.
 * EN подтянут резистором вниз: сброс/зависание = передача мертва. */
typedef struct{
    uint32_t t_ms; uint8_t bus; uint32_t id; bool ext;
    uint8_t len; uint8_t data[64];
} can_frame_t;
void Can_InitAll(void);
void Can_Process(void);          /* выгрузка кольца в лог, задача 10 мс */
bool Can_SetDiagMode(bool on);   /* true: разрешить TX на диаг. шине */
bool Can_DiagMode(void);
bool Can_SendDiag(uint32_t id,const uint8_t *data,uint8_t len);
uint32_t Can_RxCount(uint8_t bus);
uint32_t Can_Dropped(void);
uint16_t Can_BaudKbps(uint8_t bus);
#endif
