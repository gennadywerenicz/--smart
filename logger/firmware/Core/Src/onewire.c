#include "onewire.h"
#include "config.h"
#include "gpio.h"
#include <string.h>
/* ROM-адреса: заполнить после чтения Search ROM на макете.
 * Нули = адрес не прописан, датчик помечается NA, а не врёт. */
static const uint8_t kRom[3][8]={
 {0,0,0,0,0,0,0,0},{0,0,0,0,0,0,0,0},{0,0,0,0,0,0,0,0}};
static float temps[3]; static bool valid[3];
typedef enum{OW_IDLE,OW_WAIT,OW_READ} ow_state_t;
static ow_state_t st=OW_IDLE; static uint32_t t_enter=0;
static void delay_us(uint32_t us){
    uint32_t start=DWT->CYCCNT; uint32_t cyc=us*(SystemCoreClock/1000000U);
    while((DWT->CYCCNT-start)<cyc){}
}
static void ow_out(void){ GPIO_InitTypeDef g={0}; g.Pin=ONEWIRE_PIN;
    g.Mode=GPIO_MODE_OUTPUT_OD; g.Pull=GPIO_NOPULL;
    g.Speed=GPIO_SPEED_FREQ_HIGH; HAL_GPIO_Init(ONEWIRE_PORT,&g); }
static void ow_in(void){ GPIO_InitTypeDef g={0}; g.Pin=ONEWIRE_PIN;
    g.Mode=GPIO_MODE_INPUT; g.Pull=GPIO_PULLUP; HAL_GPIO_Init(ONEWIRE_PORT,&g); }
static bool ow_reset(void){
    ow_out(); HAL_GPIO_WritePin(ONEWIRE_PORT,ONEWIRE_PIN,GPIO_PIN_RESET);
    delay_us(480); ow_in(); delay_us(70);
    bool pres=(HAL_GPIO_ReadPin(ONEWIRE_PORT,ONEWIRE_PIN)==GPIO_PIN_RESET);
    delay_us(410); return pres;
}
static void ow_write(uint8_t b){
    for(int i=0;i<8;i++){ ow_out();
        HAL_GPIO_WritePin(ONEWIRE_PORT,ONEWIRE_PIN,GPIO_PIN_RESET);
        if(b&1){ delay_us(10); ow_in(); delay_us(55); }
        else{ delay_us(60); ow_in(); delay_us(5); }
        b>>=1; }
}
static uint8_t ow_read(void){ uint8_t b=0;
    for(int i=0;i<8;i++){ ow_out();
        HAL_GPIO_WritePin(ONEWIRE_PORT,ONEWIRE_PIN,GPIO_PIN_RESET);
        delay_us(5); ow_in(); delay_us(10);
        if(HAL_GPIO_ReadPin(ONEWIRE_PORT,ONEWIRE_PIN)==GPIO_PIN_SET) b|=(1<<i);
        delay_us(50); }
    return b;
}
static uint8_t crc8(const uint8_t *p,int n){ uint8_t crc=0;
    for(int i=0;i<n;i++){ uint8_t in=p[i];
        for(int b=0;b<8;b++){ uint8_t mix=(crc^in)&1; crc>>=1;
            if(mix) crc^=0x8C; in>>=1; } }
    return crc;
}
void OneWire_Init(void){
    CoreDebug->DEMCR|=CoreDebug_DEMCR_TRCENA_Msk;
    DWT->CYCCNT=0; DWT->CTRL|=DWT_CTRL_CYCCNTENA_Msk;
    ow_in(); memset(valid,0,sizeof(valid));
}
void OneWire_Process(void){
    uint32_t now=HAL_GetTick();
    switch(st){
    case OW_IDLE:
        if(ow_reset()){ ow_write(0xCC); ow_write(0x44);
            st=OW_WAIT; t_enter=now; }
        else{ memset(valid,0,sizeof(valid)); t_enter=now; st=OW_WAIT; }
        break;
    case OW_WAIT:
        if(now-t_enter>=750) st=OW_READ;
        break;
    case OW_READ:
        for(int i=0;i<CFG_DS18B20_COUNT&&i<3;i++){
            valid[i]=false;
            bool rom_set=false;
            for(int k=0;k<8;k++) if(kRom[i][k]) rom_set=true;
            if(!rom_set&&i>0) continue; /* без ROM читаем только первого */
            if(!ow_reset()) continue;
            if(rom_set){ ow_write(0x55);
                for(int k=0;k<8;k++) ow_write(kRom[i][k]); }
            else ow_write(0xCC);
            ow_write(0xBE);
            uint8_t sp[9]; for(int k=0;k<9;k++) sp[k]=ow_read();
            if(crc8(sp,9)!=0) continue;          /* битый кадр - NA */
            int16_t raw=(int16_t)((sp[1]<<8)|sp[0]);
            if(raw==0x0550) continue;            /* 85C = не успел померить */
            temps[i]=(float)raw/16.0f; valid[i]=true;
        }
        st=OW_IDLE;
        break;
    }
}
bool OneWire_Get(int idx,float *temp_c){
    if(idx<0||idx>=3||!valid[idx]) return false;
    *temp_c=temps[idx]; return true;
}
