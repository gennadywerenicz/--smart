#ifndef ADXL345_H
#define ADXL345_H
#include <stdbool.h>
bool Adxl345_Init(void);
void Adxl345_Process(float *rms_g); /* RMS за окно, для подшипника */
#endif
