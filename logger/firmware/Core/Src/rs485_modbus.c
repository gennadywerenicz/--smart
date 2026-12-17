#include "rs485_modbus.h"
#include "config.h"
#include "gpio.h"
#include "logfmt.h"
#include <string.h>
#include <stdio.h>
static UART_HandleTypeDef huart1;
static uint8_t rx_byte;
static uint8_t rx_buf[256]; static volatile uint16_t rx_len=0;
static volatile uint32_t rx_last_ms=0;
/* Список опроса: {адрес, функция 3/4, регистр, количество}.
 * Пример под типовой счётчик/датчик; правится под свои устройства. */
typedef struct{ uint8_t addr,func; uint16_t reg,count; } poll_t;
static const poll_t kPoll[]={
    {1,3,0x0000,4},
    {1,4,0x0000,2},
};
static uint16_t modbus_crc(const uint8_t *p,uint16_t n){
    uint16_t crc=0xFFFF;
    for(uint16_t i=0;i<n;i++){ crc^=p[i];
        for(int b=0;b<8;b++) crc=(crc&1)?(crc>>1)^0xA001:(crc>>1); }
    return crc;
}
void Rs485_Init(void){
    __HAL_RCC_USART1_CLK_ENABLE();
    GPIO_InitTypeDef g={0}; g.Mode=GPIO_MODE_AF_PP; g.Pull=GPIO_PULLUP;
    g.Speed=GPIO_SPEED_FREQ_HIGH; g.Alternate=GPIO_AF7_USART1;
    g.Pin=GPIO_PIN_4; HAL_GPIO_Init(GPIOC,&g);   /* TX */
    g.Pin=GPIO_PIN_5; HAL_GPIO_Init(GPIOC,&g);   /* RX */
    g.Mode=GPIO_MODE_OUTPUT_PP; g.Pull=GPIO_PULLDOWN;
    g.Pin=RS485_DE_PIN; HAL_GPIO_Init(RS485_DE_PORT,&g);
    HAL_GPIO_WritePin(RS485_DE_PORT,RS485_DE_PIN,GPIO_PIN_RESET);
    huart1.Instance=USART1;
    huart1.Init.BaudRate=CFG_RS485_BAUD;
    huart1.Init.WordLength=UART_WORDLENGTH_8B;
    huart1.Init.StopBits=UART_STOPBITS_1;
    huart1.Init.Parity=UART_PARITY_NONE;
    huart1.Init.Mode=UART_MODE_TX_RX;
    huart1.Init.HwFlowCtl=UART_HWCONTROL_NONE;
    huart1.Init.OverSampling=UART_OVERSAMPLING_16;
    HAL_UART_Init(&huart1);
    HAL_NVIC_SetPriority(USART1_IRQn,3,0);
    HAL_NVIC_EnableIRQ(USART1_IRQn);
    HAL_UART_Receive_IT(&huart1,&rx_byte,1);
}
void HAL_UART_RxCpltCallback(UART_HandleTypeDef *h){
    if(h->Instance!=USART1) return;
    if(rx_len<sizeof(rx_buf)) rx_buf[rx_len++]=rx_byte;
    rx_last_ms=HAL_GetTick();
    HAL_UART_Receive_IT(&huart1,&rx_byte,1);
}
void USART1_IRQHandler(void){ HAL_UART_IRQHandler(&huart1); }
static void send_req(const poll_t *p){
    uint8_t f[8]; f[0]=p->addr; f[1]=p->func;
    f[2]=(uint8_t)(p->reg>>8); f[3]=(uint8_t)p->reg;
    f[4]=(uint8_t)(p->count>>8); f[5]=(uint8_t)p->count;
    uint16_t crc=modbus_crc(f,6); f[6]=(uint8_t)crc; f[7]=(uint8_t)(crc>>8);
    HAL_GPIO_WritePin(RS485_DE_PORT,RS485_DE_PIN,GPIO_PIN_SET);
    HAL_UART_Transmit(&huart1,f,8,50);
    /* Ждём конца передачи, иначе обрежем последний байт */
    while(__HAL_UART_GET_FLAG(&huart1,UART_FLAG_TC)==RESET){}
    HAL_GPIO_WritePin(RS485_DE_PORT,RS485_DE_PIN,GPIO_PIN_RESET);
}
void Rs485_Process(void){
    static uint32_t last_poll=0; static uint8_t idx=0;
    uint32_t now=HAL_GetTick();
    /* Кадр считается полным после тишины 3.5 символа (~4 мс на 9600) */
    if(rx_len>0&&now-rx_last_ms>5){
        uint16_t n=rx_len; rx_len=0;
        bool crc_ok=false;
        if(n>=4){ uint16_t c=modbus_crc(rx_buf,n-2);
            crc_ok=(rx_buf[n-2]==(uint8_t)c&&rx_buf[n-1]==(uint8_t)(c>>8)); }
        char hex[129]; uint16_t m=n>64?64:n;
        static const char *hx="0123456789ABCDEF";
        for(uint16_t i=0;i<m;i++){ hex[2*i]=hx[rx_buf[i]>>4];
            hex[2*i+1]=hx[rx_buf[i]&0xF]; }
        hex[2*m]=0;
        char line[224];
        int k=Log_Format(line,sizeof(line),"%lu,RS485,%u,%u,%s",
            (unsigned long)now,n,crc_ok?1:0,hex);
        Log_Emit(line,k);
    }
    if(now-last_poll>=CFG_MODBUS_POLL_MS){
        last_poll=now;
        send_req(&kPoll[idx]);
        idx=(uint8_t)((idx+1)%(sizeof(kPoll)/sizeof(kPoll[0])));
    }
}
