#include "sensors.h"
#include "config.h"
#include "gpio.h"
#include "logfmt.h"
#include "onewire.h"
#include "adxl345.h"
#include <math.h>
#include <string.h>
#include <stdio.h>
/* АЦП1, опрос по каналам с усреднением. Для базовых датчиков
 * (ток батареи, 12 В) скорости опроса хватает; синхронная
 * выборка нужна только фазному модулю стенда, он отдельный. */
static ADC_HandleTypeDef hadc1;
static sensors_t S;
static float adc_read_v(uint32_t channel){
    ADC_ChannelConfTypeDef c={0};
    c.Channel=channel; c.Rank=ADC_REGULAR_RANK_1;
    c.SamplingTime=ADC_SAMPLETIME_247CYCLES_5;
    c.SingleDiff=ADC_SINGLE_ENDED; c.OffsetNumber=ADC_OFFSET_NONE;
    if(HAL_ADC_ConfigChannel(&hadc1,&c)!=HAL_OK) return -1.0f;
    uint32_t sum=0; const int N=16;
    for(int i=0;i<N;i++){
        if(HAL_ADC_Start(&hadc1)!=HAL_OK) return -1.0f;
        if(HAL_ADC_PollForConversion(&hadc1,10)!=HAL_OK) return -1.0f;
        sum+=HAL_ADC_GetValue(&hadc1); HAL_ADC_Stop(&hadc1);
    }
    return ((float)sum/N/4095.0f)*CFG_ADC_VREF;
}
void Sensors_Init(void){
    memset(&S,0,sizeof(S));
    __HAL_RCC_ADC12_CLK_ENABLE();
    GPIO_InitTypeDef g={0}; g.Mode=GPIO_MODE_ANALOG; g.Pull=GPIO_NOPULL;
    g.Pin=ADC_HALL_PIN|ADC_V12_PIN; HAL_GPIO_Init(GPIOA,&g);
    hadc1.Instance=ADC1;
    hadc1.Init.ClockPrescaler=ADC_CLOCK_SYNC_PCLK_DIV4;
    hadc1.Init.Resolution=ADC_RESOLUTION_12B;
    hadc1.Init.DataAlign=ADC_DATAALIGN_RIGHT;
    hadc1.Init.ScanConvMode=ADC_SCAN_DISABLE;
    hadc1.Init.EOCSelection=ADC_EOC_SINGLE_CONV;
    hadc1.Init.LowPowerAutoWait=DISABLE;
    hadc1.Init.ContinuousConvMode=DISABLE;
    hadc1.Init.NbrOfConversion=1;
    hadc1.Init.DiscontinuousConvMode=DISABLE;
    hadc1.Init.ExternalTrigConv=ADC_SOFTWARE_START;
    hadc1.Init.ExternalTrigConvEdge=ADC_EXTERNALTRIGCONVEDGE_NONE;
    hadc1.Init.DMAContinuousRequests=DISABLE;
    hadc1.Init.Overrun=ADC_OVR_DATA_OVERWRITTEN;
    hadc1.Init.OversamplingMode=DISABLE;
    HAL_ADC_Init(&hadc1);
    HAL_ADCEx_Calibration_Start(&hadc1,ADC_SINGLE_ENDED);
#if CFG_DS18B20
    OneWire_Init();
#endif
#if CFG_ADXL345
    S.vib_ok=Adxl345_Init();
#endif
}
void Sensors_Process100ms(void){
#if CFG_HALL_BATT
    float vh=adc_read_v(ADC_CHANNEL_1);
    S.batt_ok=(vh>=0);
    if(S.batt_ok) S.batt_a=(vh-CFG_HALL_ZERO_V)*CFG_HALL_A_PER_V;
#endif
#if CFG_V12
    float vv=adc_read_v(ADC_CHANNEL_2);
    S.v12_ok=(vv>=0);
    if(S.v12_ok) S.v12=vv*CFG_V12_DIVIDER;
#endif
#if CFG_DS18B20
    OneWire_Process();
    for(int i=0;i<CFG_DS18B20_COUNT&&i<3;i++)
        S.temp_ok[i]=OneWire_Get(i,&S.temp_c[i]);
#endif
#if CFG_ADXL345
    if(S.vib_ok) Adxl345_Process(&S.vib_rms_g);
#endif
}
const sensors_t* Sensors_Get(void){ return &S; }
void Sensors_LogLine(void){
    char line[256];
    /* NA вместо числа = датчика нет или он не отвечает.
     * Честная пометка, а не ноль, который выглядит как измерение. */
    char b[24],v[24],t0[24],t1[24],t2[24],vb[24];
    if(S.batt_ok) snprintf(b,sizeof(b),"%.1f",S.batt_a); else strcpy(b,"NA");
    if(S.v12_ok) snprintf(v,sizeof(v),"%.2f",S.v12); else strcpy(v,"NA");
    if(S.temp_ok[0]) snprintf(t0,sizeof(t0),"%.1f",S.temp_c[0]); else strcpy(t0,"NA");
    if(S.temp_ok[1]) snprintf(t1,sizeof(t1),"%.1f",S.temp_c[1]); else strcpy(t1,"NA");
    if(S.temp_ok[2]) snprintf(t2,sizeof(t2),"%.1f",S.temp_c[2]); else strcpy(t2,"NA");
    if(S.vib_ok) snprintf(vb,sizeof(vb),"%.3f",S.vib_rms_g); else strcpy(vb,"NA");
    int n=Log_Format(line,sizeof(line),"%lu,SENS,%s,%s,%s,%s,%s,%s",
        (unsigned long)HAL_GetTick(),b,v,t0,t1,t2,vb);
    Log_Emit(line,n);
}
