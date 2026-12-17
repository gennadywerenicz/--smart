#ifndef ONEWIRE_H
#define ONEWIRE_H
#include <stdbool.h>
/* DS18B20, неблокирующая стейт-машина: CONVERT, ожидание 750 мс
 * в фоне, чтение. Главный цикл не стоит. ROM-адреса датчиков
 * прописываются после первого запуска (см. docs), до этого
 * чтение по Skip ROM работает с одним датчиком на шине. */
void OneWire_Init(void);
void OneWire_Process(void);
bool OneWire_Get(int idx,float *temp_c);
#endif
