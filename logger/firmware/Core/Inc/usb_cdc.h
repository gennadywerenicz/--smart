#ifndef USB_CDC_H
#define USB_CDC_H
#include <stdint.h>
#include <stdbool.h>
/* Лог в ноутбук по USB CDC (виртуальный COM-порт).
 * PA11/PA12 - USB_DM/DP, нужен отдельный разъём USB на плате,
 * разъём Nucleo занят ST-LINK. Команды с ноутбука: DIAG ON/OFF,
 * OBD <pid hex>, DID <id hex> <did hex>, DTC <id hex>, STATUS. */
void UsbCdc_Init(void);
void UsbCdc_Write(const uint8_t *data,uint32_t len);
bool UsbCdc_ReadLine(char *out,uint32_t size);
#endif
