#include "usb_cdc.h"
#include "usbd_core.h"
#include "usbd_desc.h"
#include "usbd_cdc.h"
#include "usbd_cdc_if.h"
#include <string.h>
/* Кольцевые буферы TX/RX: лог не блокирует главный цикл.
 * Если ноутбук не успевает читать, строки теряются и счётчик
 * потерь пишется событием, а не виснет прошивка. */
#define TX_SIZE 8192
#define RX_SIZE 512
static uint8_t tx_ring[TX_SIZE]; static volatile uint16_t tx_h=0,tx_t=0;
static uint8_t rx_ring[RX_SIZE]; static volatile uint16_t rx_h=0,rx_t=0;
static uint8_t rx_usb[64];
static USBD_HandleTypeDef hUsb;
static volatile bool tx_busy=false;
static volatile uint32_t tx_dropped=0;
static int8_t cdc_init(void){
    USBD_CDC_SetTxBuffer(&hUsb,tx_ring,0);
    USBD_CDC_SetRxBuffer(&hUsb,rx_usb);
    return USBD_OK;
}
static int8_t cdc_deinit(void){ return USBD_OK; }
static int8_t cdc_control(uint8_t cmd,uint8_t *buf,uint16_t len){
    (void)cmd;(void)buf;(void)len; return USBD_OK;
}
static int8_t cdc_receive(uint8_t *buf,uint32_t *len){
    for(uint32_t i=0;i<*len;i++){
        uint16_t next=(uint16_t)((rx_h+1)%RX_SIZE);
        if(next!=rx_t){ rx_ring[rx_h]=buf[i]; rx_h=next; }
    }
    USBD_CDC_SetRxBuffer(&hUsb,rx_usb);
    USBD_CDC_ReceivePacket(&hUsb);
    return USBD_OK;
}
static int8_t cdc_tx_done(uint8_t *buf,uint32_t *len,uint8_t ep){
    (void)buf;(void)len;(void)ep; tx_busy=false; return USBD_OK;
}
USBD_CDC_ItfTypeDef USBD_Interface_fops_FS={
 cdc_init,cdc_deinit,cdc_control,cdc_receive,cdc_tx_done};
void UsbCdc_Init(void){
    USBD_Init(&hUsb,&FS_Desc,0);
    USBD_RegisterClass(&hUsb,&USBD_CDC);
    USBD_CDC_RegisterInterface(&hUsb,&USBD_Interface_fops_FS);
    USBD_Start(&hUsb);
}
void UsbCdc_Write(const uint8_t *data,uint32_t len){
    for(uint32_t i=0;i<len;i++){
        uint16_t next=(uint16_t)((tx_h+1)%TX_SIZE);
        if(next==tx_t){ tx_dropped++; continue; }
        tx_ring[tx_h]=data[i]; tx_h=next;
    }
    if(!tx_busy&&tx_h!=tx_t){
        /* Отправляем непрерывный кусок кольца */
        uint16_t chunk=(tx_h>tx_t)?(tx_h-tx_t):(TX_SIZE-tx_t);
        if(chunk>1024) chunk=1024;
        USBD_CDC_SetTxBuffer(&hUsb,&tx_ring[tx_t],chunk);
        if(USBD_CDC_TransmitPacket(&hUsb)==USBD_OK){
            tx_busy=true; tx_t=(uint16_t)((tx_t+chunk)%TX_SIZE);
        }
    }
}
bool UsbCdc_ReadLine(char *out,uint32_t size){
    static char line[128]; static uint32_t n=0;
    while(rx_t!=rx_h){
        char c=(char)rx_ring[rx_t]; rx_t=(uint16_t)((rx_t+1)%RX_SIZE);
        if(c=='\n'||c=='\r'){
            if(n==0) continue;
            line[n]=0; n=0;
            strncpy(out,line,size-1); out[size-1]=0;
            return true;
        }
        if(n<sizeof(line)-1) line[n++]=c;
    }
    return false;
}
