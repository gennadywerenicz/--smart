#ifndef PHASE_H
#define PHASE_H
#include <stdbool.h>
/* Опция стенда: 3 фазных тока + 3 фазных напряжения.
 * Напряжения ТОЛЬКО через изолированные датчики типа LEM LV 25-P.
 * Синхронная выборка: ADC1+ADC2 dual simultaneous по таймеру,
 * иначе углы между фазами поплывут от сдвига выборок.
 * Считаем векторы Кларка тока и напряжения, амплитуды,
 * углы векторов и сдвиг phi = angle(U)-angle(I). */
typedef struct{
    float ia,ib,ic,ua,ub,uc;
    float i_amp,u_amp,i_angle_deg,u_angle_deg,phi_deg;
    bool ok;
} phase_t;
void Phase_Init(void);
void Phase_Process(void);
const phase_t* Phase_Get(void);
void Phase_LogLine(void);
#endif
