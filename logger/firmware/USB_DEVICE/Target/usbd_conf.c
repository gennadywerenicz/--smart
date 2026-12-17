#include "usbd_conf.h"
#include "usbd_core.h"
#include "gpio.h"
#include "usbd_cdc.h"
/* Низкий уровень USB: PCD на PA11/PA12, тактовая HSI48. */
PCD_HandleTypeDef hpcd_USB_FS;
static uint32_t mem[(sizeof(USBD_CDC_HandleTypeDef)/4)+1];
void *USBD_static_malloc(uint32_t size){ (void)size; return mem; }
void USBD_static_free(void *p){ (void)p; }
USBD_StatusTypeDef USBD_LL_Init(USBD_HandleTypeDef *pdev){
    hpcd_USB_FS.Instance=USB;
    hpcd_USB_FS.Init.dev_endpoints=8;
    hpcd_USB_FS.Init.speed=PCD_SPEED_FULL;
    hpcd_USB_FS.Init.phy_itface=PCD_PHY_EMBEDDED;
    hpcd_USB_FS.Init.Sof_enable=DISABLE;
    hpcd_USB_FS.Init.low_power_enable=DISABLE;
    hpcd_USB_FS.Init.lpm_enable=DISABLE;
    hpcd_USB_FS.Init.battery_charging_enable=DISABLE;
    if(HAL_PCD_Init(&hpcd_USB_FS)!=HAL_OK) return USBD_FAIL;
    hpcd_USB_FS.pData=pdev; pdev->pData=&hpcd_USB_FS;
    return USBD_OK;
}
USBD_StatusTypeDef USBD_LL_DeInit(USBD_HandleTypeDef *pdev){
    (void)pdev; HAL_PCD_DeInit(&hpcd_USB_FS); return USBD_OK;
}
USBD_StatusTypeDef USBD_LL_Start(USBD_HandleTypeDef *pdev){
    (void)pdev; HAL_PCD_Start(&hpcd_USB_FS); return USBD_OK;
}
USBD_StatusTypeDef USBD_LL_Stop(USBD_HandleTypeDef *pdev){
    (void)pdev; HAL_PCD_Stop(&hpcd_USB_FS); return USBD_OK;
}
USBD_StatusTypeDef USBD_LL_OpenEP(USBD_HandleTypeDef *pdev,uint8_t ep,
    uint8_t type,uint16_t mps){
    (void)pdev; HAL_PCD_EP_Open(&hpcd_USB_FS,ep,mps,type); return USBD_OK;
}
USBD_StatusTypeDef USBD_LL_CloseEP(USBD_HandleTypeDef *pdev,uint8_t ep){
    (void)pdev; HAL_PCD_EP_Close(&hpcd_USB_FS,ep); return USBD_OK;
}
USBD_StatusTypeDef USBD_LL_FlushEP(USBD_HandleTypeDef *pdev,uint8_t ep){
    (void)pdev; HAL_PCD_EP_Flush(&hpcd_USB_FS,ep); return USBD_OK;
}
USBD_StatusTypeDef USBD_LL_StallEP(USBD_HandleTypeDef *pdev,uint8_t ep){
    (void)pdev; HAL_PCD_EP_SetStall(&hpcd_USB_FS,ep); return USBD_OK;
}
USBD_StatusTypeDef USBD_LL_ClearStallEP(USBD_HandleTypeDef *pdev,uint8_t ep){
    (void)pdev; HAL_PCD_EP_ClrStall(&hpcd_USB_FS,ep); return USBD_OK;
}
uint8_t USBD_LL_IsStallEP(USBD_HandleTypeDef *pdev,uint8_t ep){
    (void)pdev;
    PCD_EPTypeDef *e=(ep&0x80)?&hpcd_USB_FS.IN_ep[ep&0x7F]
                              :&hpcd_USB_FS.OUT_ep[ep&0x7F];
    return e->is_stall;
}
USBD_StatusTypeDef USBD_LL_SetUSBAddress(USBD_HandleTypeDef *pdev,uint8_t a){
    (void)pdev; HAL_PCD_SetAddress(&hpcd_USB_FS,a); return USBD_OK;
}
USBD_StatusTypeDef USBD_LL_Transmit(USBD_HandleTypeDef *pdev,uint8_t ep,
    uint8_t *buf,uint32_t size){
    (void)pdev; HAL_PCD_EP_Transmit(&hpcd_USB_FS,ep,buf,size); return USBD_OK;
}
USBD_StatusTypeDef USBD_LL_PrepareReceive(USBD_HandleTypeDef *pdev,uint8_t ep,
    uint8_t *buf,uint32_t size){
    (void)pdev; HAL_PCD_EP_Receive(&hpcd_USB_FS,ep,buf,size); return USBD_OK;
}
uint32_t USBD_LL_GetRxDataSize(USBD_HandleTypeDef *pdev,uint8_t ep){
    (void)pdev; return HAL_PCD_EP_GetRxCount(&hpcd_USB_FS,ep);
}
void HAL_PCD_MspInit(PCD_HandleTypeDef *hpcd){
    if(hpcd->Instance!=USB) return;
    RCC_PeriphCLKInitTypeDef clk={0};
    clk.PeriphClockSelection=RCC_PERIPHCLK_USB;
    clk.UsbClockSelection=RCC_USBCLKSOURCE_HSI48;
    HAL_RCCEx_PeriphCLKConfig(&clk);
    /* PA11/PA12 - выделенные USB_DM/DP, альтернативная функция не нужна */
    __HAL_RCC_USB_CLK_ENABLE();
    HAL_NVIC_SetPriority(USB_LP_IRQn,1,0);
    HAL_NVIC_EnableIRQ(USB_LP_IRQn);
}
void HAL_PCD_SetupStageCallback(PCD_HandleTypeDef *hpcd){
    USBD_LL_SetupStage(hpcd->pData,(uint8_t*)hpcd->Setup);
}
void HAL_PCD_DataOutStageCallback(PCD_HandleTypeDef *hpcd,uint8_t ep){
    USBD_LL_DataOutStage(hpcd->pData,ep,hpcd->OUT_ep[ep].xfer_buff);
}
void HAL_PCD_DataInStageCallback(PCD_HandleTypeDef *hpcd,uint8_t ep){
    USBD_LL_DataInStage(hpcd->pData,ep,hpcd->IN_ep[ep].xfer_buff);
}
void HAL_PCD_SOFCallback(PCD_HandleTypeDef *hpcd){
    USBD_LL_SOF(hpcd->pData);
}
void HAL_PCD_ResetCallback(PCD_HandleTypeDef *hpcd){
    USBD_SpeedTypeDef sp=USBD_SPEED_FULL;
    USBD_LL_SetSpeed(hpcd->pData,sp);
    USBD_LL_Reset(hpcd->pData);
}
void HAL_PCD_SuspendCallback(PCD_HandleTypeDef *hpcd){
    USBD_LL_Suspend(hpcd->pData);
}
void HAL_PCD_ResumeCallback(PCD_HandleTypeDef *hpcd){
    USBD_LL_Resume(hpcd->pData);
}
void HAL_PCD_ISOOUTIncompleteCallback(PCD_HandleTypeDef *hpcd,uint8_t ep){
    USBD_LL_IsoOUTIncomplete(hpcd->pData,ep);
}
void HAL_PCD_ISOINIncompleteCallback(PCD_HandleTypeDef *hpcd,uint8_t ep){
    USBD_LL_IsoINIncomplete(hpcd->pData,ep);
}
void HAL_PCD_ConnectCallback(PCD_HandleTypeDef *hpcd){
    USBD_LL_DevConnected(hpcd->pData);
}
void HAL_PCD_DisconnectCallback(PCD_HandleTypeDef *hpcd){
    USBD_LL_DevDisconnected(hpcd->pData);
}
void USB_LP_IRQHandler(void){ HAL_PCD_IRQHandler(&hpcd_USB_FS); }
