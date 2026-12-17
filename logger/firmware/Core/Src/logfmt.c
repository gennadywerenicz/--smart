#include "logfmt.h"
#include "config.h"
#include <stdio.h>
#include <stdarg.h>
#include <string.h>
#include "stm32g4xx_hal.h"
#if CFG_USB_CDC_LOG
#include "usb_cdc.h"
#endif
uint16_t Log_Crc16(const char *s, uint32_t len){
    uint16_t crc=0xFFFF;
    for(uint32_t i=0;i<len;i++){ crc^=(uint16_t)(uint8_t)s[i]<<8;
        for(int b=0;b<8;b++) crc=(crc&0x8000)?(uint16_t)((crc<<1)^0x1021):(uint16_t)(crc<<1); }
    return crc;
}
int Log_Format(char *out,uint32_t out_size,const char *fmt,...){
    va_list ap; va_start(ap,fmt);
    int n=vsnprintf(out,out_size,fmt,ap); va_end(ap);
    if(n<0||(uint32_t)n>=out_size) return 0;
    uint16_t crc=Log_Crc16(out,(uint32_t)n);
    int m=snprintf(out+n,out_size-(uint32_t)n,"*%04X\r\n",crc);
    if(m<0) return 0;
    return n+m;
}
void Log_Emit(const char *line,int len){
    if(len<=0) return;
#if CFG_USB_CDC_LOG
    UsbCdc_Write((const uint8_t*)line,(uint32_t)len);
#endif
#if CFG_SD_LOG
    /* TODO: запись на SD через FatFs, см. README. Флаг выключен. */
#endif
}
void Log_Event(const char *fmt,...){
    char body[160], line[192]; va_list ap; va_start(ap,fmt);
    vsnprintf(body,sizeof(body),fmt,ap); va_end(ap);
    int n=Log_Format(line,sizeof(line),"%lu,EVT,%s",
        (unsigned long)HAL_GetTick(),body);
    Log_Emit(line,n);
}
