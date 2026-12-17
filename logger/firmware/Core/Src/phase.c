#include "phase.h"
#include "config.h"
#include "gpio.h"
#include "logfmt.h"
#include "stm32g4xx_hal.h"
#include <math.h>
#include <string.h>
#if CFG_PHASE_3PH
/* Полная реализация стендового модуля. Включается флагом,
 * когда железо (Холлы фаз + LEM LV) реально подключено.
 * Выборка: TIM6 триггерит ADC1, ADC2 в dual simultaneous;
 * здесь упрощённо читаем регулярные каналы по таймеру задачи,
 * аппаратный триггер настраивается при разводке платы стенда
 * и сверяется осциллографом - см. docs/HARDWARE.md. */
static phase_t P;
static ADC_HandleTypeDef hadc2;
static float read_ch(ADC_HandleTypeDef *h,uint32_t ch){
    ADC_ChannelConfTypeDef c={0}; c.Channel=ch;
    c.Rank=ADC_REGULAR_RANK_1; c.SamplingTime=ADC_SAMPLETIME_47CYCLES_5;
    c.SingleDiff=ADC_SINGLE_ENDED; c.OffsetNumber=ADC_OFFSET_NONE;
    if(HAL_ADC_ConfigChannel(h,&c)!=HAL_OK) return 0;
    HAL_ADC_Start(h); HAL_ADC_PollForConversion(h,5);
    float v=(float)HAL_ADC_GetValue(h)/4095.0f*CFG_ADC_VREF;
    HAL_ADC_Stop(h); return v;
}
void Phase_Init(void){
    memset(&P,0,sizeof(P));
    __HAL_RCC_ADC12_CLK_ENABLE();
    GPIO_InitTypeDef g={0}; g.Mode=GPIO_MODE_ANALOG; g.Pull=GPIO_NOPULL;
    g.Pin=ADC_IA_PIN|ADC_IB_PIN; HAL_GPIO_Init(GPIOB,&g);
    g.Pin=ADC_IC_PIN|ADC_UA_PIN|ADC_UB_PIN|ADC_UC_PIN;
    HAL_GPIO_Init(GPIOC,&g);
    hadc2.Instance=ADC2;
    hadc2.Init.ClockPrescaler=ADC_CLOCK_SYNC_PCLK_DIV4;
    hadc2.Init.Resolution=ADC_RESOLUTION_12B;
    hadc2.Init.DataAlign=ADC_DATAALIGN_RIGHT;
    hadc2.Init.ScanConvMode=ADC_SCAN_DISABLE;
    hadc2.Init.EOCSelection=ADC_EOC_SINGLE_CONV;
    hadc2.Init.ContinuousConvMode=DISABLE;
    hadc2.Init.NbrOfConversion=1;
    hadc2.Init.DiscontinuousConvMode=DISABLE;
    hadc2.Init.ExternalTrigConv=ADC_SOFTWARE_START;
    hadc2.Init.ExternalTrigConvEdge=ADC_EXTERNALTRIGCONVEDGE_NONE;
    hadc2.Init.DMAContinuousRequests=DISABLE;
    hadc2.Init.Overrun=ADC_OVR_DATA_OVERWRITTEN;
    hadc2.Init.OversamplingMode=DISABLE;
    hadc2.Init.LowPowerAutoWait=DISABLE;
    HAL_ADC_Init(&hadc2);
    HAL_ADCEx_Calibration_Start(&hadc2,ADC_SINGLE_ENDED);
    P.ok=true;
}
static void clarke(float a,float b,float c,float *alpha,float *beta){
    *alpha=(2.0f/3.0f)*(a-0.5f*b-0.5f*c);
    *beta=(2.0f/3.0f)*(0.8660254f*b-0.8660254f*c);
}
void Phase_Process(void){
    /* Каналы сверить с даташитом: PB0/PB1/PC0 токи, PC1/PC2/PC3 напряжения */
    P.ia=(read_ch(&hadc2,ADC_CHANNEL_15)-CFG_PHASE_I_ZERO_V)*CFG_PHASE_I_A_PER_V;
    P.ib=(read_ch(&hadc2,ADC_CHANNEL_12)-CFG_PHASE_I_ZERO_V)*CFG_PHASE_I_A_PER_V;
    P.ic=(read_ch(&hadc2,ADC_CHANNEL_6)-CFG_PHASE_I_ZERO_V)*CFG_PHASE_I_A_PER_V;
    P.ua=(read_ch(&hadc2,ADC_CHANNEL_7)-CFG_PHASE_U_ZERO_V)*CFG_PHASE_U_V_PER_V;
    P.ub=(read_ch(&hadc2,ADC_CHANNEL_8)-CFG_PHASE_U_ZERO_V)*CFG_PHASE_U_V_PER_V;
    P.uc=(read_ch(&hadc2,ADC_CHANNEL_9)-CFG_PHASE_U_ZERO_V)*CFG_PHASE_U_V_PER_V;
    float ia_,ib_,ua_,ub_;
    clarke(P.ia,P.ib,P.ic,&ia_,&ib_);
    clarke(P.ua,P.ub,P.uc,&ua_,&ub_);
    P.i_amp=sqrtf(ia_*ia_+ib_*ib_);
    P.u_amp=sqrtf(ua_*ua_+ub_*ub_);
    P.i_angle_deg=atan2f(ib_,ia_)*57.29578f;
    P.u_angle_deg=atan2f(ub_,ua_)*57.29578f;
    P.phi_deg=P.u_angle_deg-P.i_angle_deg;
    while(P.phi_deg>180.0f)P.phi_deg-=360.0f;
    while(P.phi_deg<-180.0f)P.phi_deg+=360.0f;
}
const phase_t* Phase_Get(void){ return &P; }
void Phase_LogLine(void){
    char line[256];
    int n=Log_Format(line,sizeof(line),
      "%lu,PHASE,%.1f,%.1f,%.1f,%.1f,%.1f,%.1f,%.1f,%.1f,%.1f",
      (unsigned long)HAL_GetTick(),P.ia,P.ib,P.ic,P.ua,P.ub,P.uc,
      P.i_amp,P.u_amp,P.phi_deg);
    Log_Emit(line,n);
}
#else
/* Модуль выключен: честная пометка в логе раз в минуту из main,
 * а не нули, похожие на измерения. */
static phase_t P;
void Phase_Init(void){ memset(&P,0,sizeof(P)); P.ok=false; }
void Phase_Process(void){}
const phase_t* Phase_Get(void){ return &P; }
void Phase_LogLine(void){
    char line[96];
    int n=Log_Format(line,sizeof(line),"%lu,PHASE,NA",
        (unsigned long)HAL_GetTick());
    Log_Emit(line,n);
}
#endif
