#ifndef DIAG_H
#define DIAG_H
#include <stdint.h>
#include <stdbool.h>
/* Диагностика за шлюзом: ISO-TP (ISO 15765-2) + базовые
 * OBD-II (режим 01/03/09) и UDS (0x10,0x22,0x19,0x3E).
 * Работает только при включённом диагностическом режиме CAN.
 * Никаких записей в блоки, никаких подмен кадров: только чтение. */
void Diag_Init(void);
void Diag_Process(void);
void Diag_OnCanFrame(uint8_t bus,uint32_t id,const uint8_t *data,uint8_t len);
bool Diag_RequestObdPid(uint8_t pid);
bool Diag_RequestUdsDid(uint32_t req_id,uint16_t did);
bool Diag_ReadDtc(uint32_t req_id);
#endif
