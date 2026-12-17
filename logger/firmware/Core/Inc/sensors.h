#ifndef SENSORS_H
#define SENSORS_H
#include <stdint.h>
#include <stdbool.h>
typedef struct{
    float batt_a; bool batt_ok;
    float v12;    bool v12_ok;
    float temp_c[3]; bool temp_ok[3];
    float vib_rms_g; bool vib_ok;
} sensors_t;
void Sensors_Init(void);
void Sensors_Process100ms(void);
const sensors_t* Sensors_Get(void);
void Sensors_LogLine(void); /* строка SENS раз в секунду */
#endif
