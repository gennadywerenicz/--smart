#include "can_bus.h"
#include "diag.h"
#include "config.h"
#include "gpio.h"
#include "logfmt.h"
#include <string.h>
#include <stdio.h>
/* Тактовая FDCAN = 80 МГц (PLLQ). Битрейт: 80М / presc / 16.
 * 125к: presc40, 250к:20, 500к:10, 1000к:5. Точка выборки 87.5%. */
static FDCAN_HandleTypeDef hcan[3];
static const uint16_t kBauds[4]={125,250,500,1000};
static uint16_t baud_kbps[3]={0,0,0};
static volatile uint32_t rx_count[3]={0,0,0};
static volatile uint32_t dropped=0;
static bool diag_mode=false;
/* Кольцо приема: прерывание только кладет, лог пишет задача.
 * Размер с запасом под всплески; переполнение считается, не молчим. */
#define RING_SIZE 256
static can_frame_t ring[RING_SIZE];
static volatile uint16_t r_head=0,r_tail=0;
static void ring_push(const can_frame_t *f){
    uint16_t next=(uint16_t)((r_head+1)%RING_SIZE);
    if(next==r_tail){ dropped++; return; }
    ring[r_head]=*f; r_head=next;
}
static bool ring_pop(can_frame_t *f){
    if(r_head==r_tail) return false;
    *f=ring[r_tail]; r_tail=(uint16_t)((r_tail+1)%RING_SIZE); return true;
}
static void gpio_can(GPIO_TypeDef *p,uint16_t pin,uint8_t af){
    GPIO_InitTypeDef g={0}; g.Pin=pin; g.Mode=GPIO_MODE_AF_PP;
    g.Pull=GPIO_NOPULL; g.Speed=GPIO_SPEED_FREQ_HIGH; g.Alternate=af;
    HAL_GPIO_Init(p,&g);
}
static void gpio_en(GPIO_TypeDef *p,uint16_t pin){
    GPIO_InitTypeDef g={0}; g.Pin=pin; g.Mode=GPIO_MODE_OUTPUT_PP;
    g.Pull=GPIO_PULLDOWN; g.Speed=GPIO_SPEED_FREQ_LOW;
    HAL_GPIO_WritePin(p,pin,GPIO_PIN_RESET); HAL_GPIO_Init(p,&g);
}
static uint32_t presc_for(uint16_t kbps){
    switch(kbps){case 125:return 40;case 250:return 20;
                 case 500:return 10;default:return 5;}
}
static bool can_start(uint8_t bus,uint16_t kbps,bool monitor){
    FDCAN_HandleTypeDef *h=&hcan[bus];
    if(h->Instance) HAL_FDCAN_DeInit(h);
    memset(h,0,sizeof(*h));
    h->Instance=(bus==0)?FDCAN1:(bus==1)?FDCAN2:FDCAN3;
    h->Init.ClockDivider=FDCAN_CLOCK_DIV1;
    h->Init.FrameFormat=FDCAN_FRAME_CLASSIC;
    h->Init.Mode=monitor?FDCAN_MODE_BUS_MONITORING:FDCAN_MODE_NORMAL;
    h->Init.AutoRetransmission=ENABLE;
    h->Init.TransmitPause=DISABLE;
    h->Init.ProtocolException=DISABLE;
    h->Init.NominalPrescaler=presc_for(kbps);
    h->Init.NominalSyncJumpWidth=1;
    h->Init.NominalTimeSeg1=13;
    h->Init.NominalTimeSeg2=2;
    h->Init.DataPrescaler=1; h->Init.DataSyncJumpWidth=1;
    h->Init.DataTimeSeg1=1; h->Init.DataTimeSeg2=1;
    h->Init.StdFiltersNbr=0; h->Init.ExtFiltersNbr=0;
    h->Init.TxFifoQueueMode=FDCAN_TX_FIFO_OPERATION;
    if(HAL_FDCAN_Init(h)!=HAL_OK) return false;
    /* Принимать все: фильтрация при просмотре, не при записи.
     * Иначе потеряем кадры, которые завтра окажутся важными. */
    HAL_FDCAN_ConfigGlobalFilter(h,FDCAN_ACCEPT_IN_RX_FIFO0,
        FDCAN_ACCEPT_IN_RX_FIFO0,FDCAN_REJECT_REMOTE,FDCAN_REJECT_REMOTE);
    if(HAL_FDCAN_Start(h)!=HAL_OK) return false;
    HAL_FDCAN_ActivateNotification(h,FDCAN_IT_RX_FIFO0_NEW_MESSAGE,0);
    baud_kbps[bus]=kbps;
    return true;
}
/* Автоподбор скорости: слушаем каждую скорость окно CFG_CAN_AUTOBAUD_MS,
 * считаем принятые кадры. Скорость с кадрами и без шквала ошибок - наша.
 * В monitoring мы шине не мешаем, поэтому перебор безопасен. */
static uint16_t autobaud(uint8_t bus){
#if CFG_CAN_AUTOBAUD
    uint16_t best=0; uint32_t best_cnt=0;
    for(int i=0;i<4;i++){
        if(!can_start(bus,kBauds[i],true)) continue;
        uint32_t start_count=rx_count[bus];
        uint32_t t0=HAL_GetTick();
        while(HAL_GetTick()-t0<CFG_CAN_AUTOBAUD_MS){ /* окно прослушивания */ }
        uint32_t cnt=rx_count[bus]-start_count;
        if(cnt>best_cnt){ best_cnt=cnt; best=kBauds[i]; }
        if(cnt>20) break; /* уверенно нашли, дальше не перебираем */
    }
    if(best==0) best=CFG_CAN_FIXED_KBPS; /* шина молчит: ставим типовую */
    can_start(bus,best,true);
    return best;
#else
    can_start(bus,CFG_CAN_FIXED_KBPS,true);
    return CFG_CAN_FIXED_KBPS;
#endif
}
void Can_InitAll(void){
    __HAL_RCC_GPIOA_CLK_ENABLE(); __HAL_RCC_GPIOB_CLK_ENABLE();
    __HAL_RCC_GPIOC_CLK_ENABLE();
    __HAL_RCC_FDCAN_CLK_ENABLE();
    gpio_can(CAN1_RX_PORT,CAN1_RX_PIN,GPIO_AF9_FDCAN1);
    gpio_can(CAN1_TX_PORT,CAN1_TX_PIN,GPIO_AF9_FDCAN1);
    gpio_can(CAN2_RX_PORT,CAN2_RX_PIN,GPIO_AF9_FDCAN2);
    gpio_can(CAN2_TX_PORT,CAN2_TX_PIN,GPIO_AF9_FDCAN2);
    gpio_can(CAN3_RX_PORT,CAN3_RX_PIN,GPIO_AF11_FDCAN3);
    gpio_can(CAN3_TX_PORT,CAN3_TX_PIN,GPIO_AF11_FDCAN3);
    gpio_en(CAN1_EN_PORT,CAN1_EN_PIN);
    gpio_en(CAN2_EN_PORT,CAN2_EN_PIN);
    gpio_en(CAN3_EN_PORT,CAN3_EN_PIN);
    HAL_NVIC_SetPriority(FDCAN1_IT0_IRQn,2,0);
    HAL_NVIC_SetPriority(FDCAN2_IT0_IRQn,2,0);
    HAL_NVIC_SetPriority(FDCAN3_IT0_IRQn,2,0);
    HAL_NVIC_EnableIRQ(FDCAN1_IT0_IRQn);
    HAL_NVIC_EnableIRQ(FDCAN2_IT0_IRQn);
    HAL_NVIC_EnableIRQ(FDCAN3_IT0_IRQn);
    for(uint8_t b=0;b<CFG_CAN_BUSES;b++) autobaud(b);
}
bool Can_SetDiagMode(bool on){
    uint8_t bus=CFG_DIAG_BUS;
    GPIO_TypeDef *enp=(bus==0)?CAN1_EN_PORT:(bus==1)?CAN2_EN_PORT:CAN3_EN_PORT;
    uint16_t enpin=(bus==0)?CAN1_EN_PIN:(bus==1)?CAN2_EN_PIN:CAN3_EN_PIN;
    if(on){
        if(!can_start(bus,baud_kbps[bus],false)) return false;
        HAL_GPIO_WritePin(enp,enpin,GPIO_PIN_SET);
        diag_mode=true;
        Log_Event("DIAG_ON,bus=%u,baud=%u",bus,baud_kbps[bus]);
    }else{
        HAL_GPIO_WritePin(enp,enpin,GPIO_PIN_RESET);
        can_start(bus,baud_kbps[bus],true);
        diag_mode=false;
        Log_Event("DIAG_OFF,bus=%u",bus);
    }
    return true;
}
bool Can_DiagMode(void){ return diag_mode; }
bool Can_SendDiag(uint32_t id,const uint8_t *data,uint8_t len){
    if(!diag_mode||len>8) return false;
    FDCAN_TxHeaderTypeDef tx={0};
    tx.Identifier=id; tx.IdType=FDCAN_STANDARD_ID;
    tx.TxFrameType=FDCAN_DATA_FRAME;
    tx.DataLength=(uint32_t)len<<16; /* DLC в старших битах у HAL G4 */
    tx.ErrorStateIndicator=FDCAN_ESI_ACTIVE;
    tx.BitRateSwitch=FDCAN_BRS_OFF; tx.FDFormat=FDCAN_CLASSIC_CAN;
    tx.TxEventFifoControl=FDCAN_NO_TX_EVENTS; tx.MessageMarker=0;
    return HAL_FDCAN_AddMessageToTxFifoQ(&hcan[CFG_DIAG_BUS],&tx,
        (uint8_t*)data)==HAL_OK;
}
void Can_Process(void){
    can_frame_t f; char line[256]; char hex[129];
    while(ring_pop(&f)){
        static const char *hx="0123456789ABCDEF";
        for(uint8_t i=0;i<f.len;i++){ hex[2*i]=hx[f.data[i]>>4];
            hex[2*i+1]=hx[f.data[i]&0xF]; }
        hex[2*f.len]=0;
        int n=Log_Format(line,sizeof(line),"%lu,CAN,%u,%lX,%u,%u,%s",
            (unsigned long)f.t_ms,f.bus,(unsigned long)f.id,
            f.ext?1:0,f.len,hex);
        Log_Emit(line,n);
    }
}
uint32_t Can_RxCount(uint8_t bus){ return rx_count[bus]; }
uint32_t Can_Dropped(void){ return dropped; }
uint16_t Can_BaudKbps(uint8_t bus){ return baud_kbps[bus]; }
/* Прерывания: только забрать кадр в кольцо. Никакого лога и printf. */
static void rx_irq(uint8_t bus){
    FDCAN_RxHeaderTypeDef rx; can_frame_t f;
    while(HAL_FDCAN_GetRxFifoFillLevel(&hcan[bus],FDCAN_RX_FIFO0)>0){
        if(HAL_FDCAN_GetRxMessage(&hcan[bus],FDCAN_RX_FIFO0,&rx,f.data)!=HAL_OK)
            break;
        f.t_ms=HAL_GetTick(); f.bus=bus; f.id=rx.Identifier;
        f.ext=(rx.IdType==FDCAN_EXTENDED_ID);
        f.len=(uint8_t)(rx.DataLength>>16);
        if(f.len>64) f.len=64;
        rx_count[bus]++;
        ring_push(&f);
        Diag_OnCanFrame(bus,f.id,f.data,f.len);
    }
}
void HAL_FDCAN_RxFifo0Callback(FDCAN_HandleTypeDef *h,uint32_t it){
    (void)it;
    if(h->Instance==FDCAN1) rx_irq(0);
    else if(h->Instance==FDCAN2) rx_irq(1);
    else if(h->Instance==FDCAN3) rx_irq(2);
}
void FDCAN1_IT0_IRQHandler(void){ HAL_FDCAN_IRQHandler(&hcan[0]); }
void FDCAN2_IT0_IRQHandler(void){ HAL_FDCAN_IRQHandler(&hcan[1]); }
void FDCAN3_IT0_IRQHandler(void){ HAL_FDCAN_IRQHandler(&hcan[2]); }
