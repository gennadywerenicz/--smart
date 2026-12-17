#include "diag.h"
#include "config.h"
#include "can_bus.h"
#include "logfmt.h"
#include "stm32g4xx_hal.h"
#include <string.h>
#include <stdio.h>
/* ISO-TP приём: Single Frame и First/Consecutive с Flow Control.
 * Передача запросов короткая (SF), ответы могут быть длинными -
 * собираем до 512 байт и пишем в лог одной строкой DIAG. */
#define ISOTP_MAX 512
static uint8_t rx_buf[ISOTP_MAX];
static uint16_t rx_len=0,rx_expect=0;
static uint8_t rx_seq=0;
static uint32_t rx_id=0;
static volatile bool rx_ready=false;
static uint32_t last_tester_ms=0;
void Diag_Init(void){ rx_len=rx_expect=0; rx_ready=false; }
static bool send_sf(uint32_t id,const uint8_t *p,uint8_t len){
    uint8_t f[8]={0}; f[0]=len; memcpy(f+1,p,len);
    return Can_SendDiag(id,f,8);
}
bool Diag_RequestObdPid(uint8_t pid){
    if(!Can_DiagMode()) return false;
    uint8_t req[2]={0x01,pid};
    return send_sf(0x7DF,req,2); /* функциональный адрес OBD */
}
bool Diag_RequestUdsDid(uint32_t req_id,uint16_t did){
    if(!Can_DiagMode()) return false;
    uint8_t req[3]={0x22,(uint8_t)(did>>8),(uint8_t)did};
    return send_sf(req_id,req,3);
}
bool Diag_ReadDtc(uint32_t req_id){
    if(!Can_DiagMode()) return false;
    uint8_t req[2]={0x19,0x02}; /* UDS: DTC по маске статуса */
    return send_sf(req_id,req,2);
}
/* Вызывается из прерывания CAN: только копирование и сборка,
 * никакой записи в лог здесь. Готовый ответ забирает Diag_Process. */
void Diag_OnCanFrame(uint8_t bus,uint32_t id,const uint8_t *d,uint8_t len){
    if(bus!=CFG_DIAG_BUS||len==0) return;
    uint8_t pci=d[0]>>4;
    if(pci==0){ /* Single Frame */
        uint8_t n=d[0]&0x0F; if(n>7)n=7;
        memcpy(rx_buf,d+1,n); rx_len=n; rx_id=id; rx_ready=true;
    }else if(pci==1&&len>=2){ /* First Frame */
        rx_expect=(uint16_t)(((d[0]&0x0F)<<8)|d[1]);
        if(rx_expect>ISOTP_MAX) rx_expect=ISOTP_MAX;
        uint8_t n=(uint8_t)(len-2); if(n>6)n=6;
        memcpy(rx_buf,d+2,n); rx_len=n; rx_seq=1; rx_id=id;
        /* Flow Control: CTS, блок без ограничений, STmin 0 */
        uint8_t fc[8]={0x30,0x00,0x00,0,0,0,0,0};
        Can_SendDiag(id-8,fc,8); /* типовой ответный адрес = запрос+8 */
    }else if(pci==2){ /* Consecutive Frame */
        if((d[0]&0x0F)!=rx_seq) { rx_expect=0; return; }
        rx_seq=(uint8_t)((rx_seq+1)&0x0F);
        uint8_t n=(uint8_t)(len-1);
        if(rx_len+n>ISOTP_MAX) n=(uint8_t)(ISOTP_MAX-rx_len);
        memcpy(rx_buf+rx_len,d+1,n); rx_len=(uint16_t)(rx_len+n);
        if(rx_len>=rx_expect) rx_ready=true;
    }
}
void Diag_Process(void){
    if(rx_ready){
        rx_ready=false;
        char hex[2*256+1]; uint16_t n=rx_len>256?256:rx_len;
        static const char *hx="0123456789ABCDEF";
        for(uint16_t i=0;i<n;i++){ hex[2*i]=hx[rx_buf[i]>>4];
            hex[2*i+1]=hx[rx_buf[i]&0xF]; }
        hex[2*n]=0;
        char line[600];
        int m=Log_Format(line,sizeof(line),"%lu,DIAG,%lX,%u,%s",
            (unsigned long)HAL_GetTick(),(unsigned long)rx_id,rx_len,hex);
        Log_Emit(line,m);
        rx_len=rx_expect=0;
    }
    /* TesterPresent раз в 2 с, пока сессия открыта, иначе шлюз её закроет */
    if(Can_DiagMode()&&HAL_GetTick()-last_tester_ms>2000){
        last_tester_ms=HAL_GetTick();
        uint8_t req[2]={0x3E,0x80}; /* suppress positive response */
        send_sf(0x7DF,req,2);
    }
}
