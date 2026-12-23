/* ============================================================
 * ЛОГГЕР универсальный для электромобилей. Nucleo-G474RE.
 * Чистый C, HAL, без FreeRTOS: планировщик на HAL_GetTick.
 * Задачи: 10 мс CAN/диагностика/RS485/USB-команды,
 * 100 мс датчики, 1 с строка датчиков и статус.
 * Никаких delay и блокировок в главном цикле.
 * ============================================================ */
#include "stm32g4xx_hal.h"
#include "config.h"
#include "gpio.h"
#include "logfmt.h"
#include "can_bus.h"
#include "diag.h"
#include "sensors.h"
#include "phase.h"
#include "rs485_modbus.h"
#include "usb_cdc.h"
#include <string.h>
#include <stdlib.h>
#include <stdio.h>
static IWDG_HandleTypeDef hiwdg;
static void clock_init(void){
    /* HSI 16 МГц -> PLL: M=2 (8), N=40 (320), R=2 => SYSCLK 160 МГц,
     * Q=4 => 80 МГц на FDCAN. HSI48 отдельно для USB. */
    RCC_OscInitTypeDef osc={0};
    osc.OscillatorType=RCC_OSCILLATORTYPE_HSI|RCC_OSCILLATORTYPE_HSI48;
    osc.HSIState=RCC_HSI_ON; osc.HSI48State=RCC_HSI48_ON;
    osc.HSICalibrationValue=RCC_HSICALIBRATION_DEFAULT;
    osc.PLL.PLLState=RCC_PLL_ON; osc.PLL.PLLSource=RCC_PLLSOURCE_HSI;
    osc.PLL.PLLM=RCC_PLLM_DIV2; osc.PLL.PLLN=40;
    osc.PLL.PLLP=RCC_PLLP_DIV2; osc.PLL.PLLQ=RCC_PLLQ_DIV4;
    osc.PLL.PLLR=RCC_PLLR_DIV2;
    HAL_RCC_OscConfig(&osc);
    RCC_ClkInitTypeDef clk={0};
    clk.ClockType=RCC_CLOCKTYPE_SYSCLK|RCC_CLOCKTYPE_HCLK|
                  RCC_CLOCKTYPE_PCLK1|RCC_CLOCKTYPE_PCLK2;
    clk.SYSCLKSource=RCC_SYSCLKSOURCE_PLLCLK;
    clk.AHBCLKDivider=RCC_SYSCLK_DIV1;
    clk.APB1CLKDivider=RCC_HCLK_DIV1;
    clk.APB2CLKDivider=RCC_HCLK_DIV1;
    HAL_RCC_ClockConfig(&clk,FLASH_LATENCY_4);
    RCC_PeriphCLKInitTypeDef per={0};
    per.PeriphClockSelection=RCC_PERIPHCLK_FDCAN;
    per.FdcanClockSelection=RCC_FDCANCLKSOURCE_PLL;
    HAL_RCCEx_PeriphCLKConfig(&per);
}
static void gpio_misc(void){
    __HAL_RCC_GPIOC_CLK_ENABLE(); __HAL_RCC_GPIOA_CLK_ENABLE();
    GPIO_InitTypeDef g={0};
    g.Pin=BTN_PIN; g.Mode=GPIO_MODE_INPUT; g.Pull=GPIO_NOPULL;
    HAL_GPIO_Init(BTN_PORT,&g);
    g.Pin=LED_PIN; g.Mode=GPIO_MODE_OUTPUT_PP; g.Pull=GPIO_NOPULL;
    HAL_GPIO_Init(LED_PORT,&g);
}
static void watchdog_init(void){
    hiwdg.Instance=IWDG;
    hiwdg.Init.Prescaler=IWDG_PRESCALER_64;
    hiwdg.Init.Reload=2000; /* ~4 с при LSI 32 кГц */
    hiwdg.Init.Window=IWDG_WINDOW_DISABLE;
    HAL_IWDG_Init(&hiwdg);
}
static void handle_command(char *cmd){
    if(strcmp(cmd,"DIAG ON")==0) Can_SetDiagMode(true);
    else if(strcmp(cmd,"DIAG OFF")==0) Can_SetDiagMode(false);
    /* MARK [заметка]: метка синхронизации со сканером/видео.
     * Человек одновременно жмёт MARK здесь и метку записи в Launch
     * (или говорит время вслух): в логе EVT MARKER с t_ms прибора,
     * конвертер кладёт её в events.json типом manual_marker, по ней
     * два лога совмещаются и смещение записывается в кейс.
     * Кнопка Nucleo для этого не используется: она переключает
     * диагностику, смешивать два смысла на одной кнопке нельзя. */
    else if(strcmp(cmd,"MARK")==0) Log_Event("MARKER");
    else if(strncmp(cmd,"MARK ",5)==0) Log_Event("MARKER,%s",cmd+5);
    else if(strncmp(cmd,"OBD ",4)==0)
        Diag_RequestObdPid((uint8_t)strtol(cmd+4,NULL,16));
    else if(strncmp(cmd,"DID ",4)==0){
        char *end; long id=strtol(cmd+4,&end,16);
        long did=strtol(end,NULL,16);
        Diag_RequestUdsDid((uint32_t)id,(uint16_t)did);
    }
    else if(strncmp(cmd,"DTC ",4)==0)
        Diag_ReadDtc((uint32_t)strtol(cmd+4,NULL,16));
    else if(strcmp(cmd,"STATUS")==0)
        Log_Event("STATUS,baud=%u/%u/%u,rx=%lu/%lu/%lu,drop=%lu,diag=%u",
          Can_BaudKbps(0),Can_BaudKbps(1),Can_BaudKbps(2),
          (unsigned long)Can_RxCount(0),(unsigned long)Can_RxCount(1),
          (unsigned long)Can_RxCount(2),(unsigned long)Can_Dropped(),
          Can_DiagMode()?1:0);
    else Log_Event("UNKNOWN_CMD,%s",cmd);
}
int main(void){
    HAL_Init();
    clock_init();
    gpio_misc();
#if CFG_USB_CDC_LOG
    UsbCdc_Init();
#endif
    Can_InitAll();
    Diag_Init();
    Sensors_Init();
    Phase_Init();
#if CFG_RS485_MODBUS
    Rs485_Init();
#endif
    watchdog_init();
    Log_Event("BOOT,LOGGER,%s,baud=%u/%u/%u,phase=%u,rs485=%u",
        CFG_FIRMWARE_VERSION,Can_BaudKbps(0),Can_BaudKbps(1),
        Can_BaudKbps(2),CFG_PHASE_3PH,CFG_RS485_MODBUS);
    uint32_t t_fast=0,t_sens=0,t_log=0,t_led=0,t_phase_na=0;
    bool btn_prev=true;
    while(1){
        uint32_t now=HAL_GetTick();
        if(now-t_fast>=CFG_TASK_FAST_MS){
            t_fast=now;
            Can_Process();
            Diag_Process();
#if CFG_RS485_MODBUS
            Rs485_Process();
#endif
            char cmd[128];
            while(UsbCdc_ReadLine(cmd,sizeof(cmd))) handle_command(cmd);
            /* Кнопка Nucleo: переключение диагностического режима.
             * Сознательное действие человека, а не самопроизвольное. */
            bool btn=(HAL_GPIO_ReadPin(BTN_PORT,BTN_PIN)==GPIO_PIN_SET);
            if(btn_prev&&!btn) Can_SetDiagMode(!Can_DiagMode());
            btn_prev=btn;
        }
        if(now-t_sens>=CFG_TASK_SENS_MS){
            t_sens=now;
            Sensors_Process100ms();
#if CFG_PHASE_3PH
            Phase_Process();
#endif
        }
        if(now-t_log>=CFG_TASK_LOG_MS){
            t_log=now;
            Sensors_LogLine();
#if CFG_PHASE_3PH
            Phase_LogLine();
#else
            if(now-t_phase_na>=60000){ t_phase_na=now; Phase_LogLine(); }
#endif
        }
        if(now-t_led>=500){
            t_led=now;
            HAL_GPIO_TogglePin(LED_PORT,LED_PIN);
        }
        HAL_IWDG_Refresh(&hiwdg);
    }
}
void SysTick_Handler(void){ HAL_IncTick(); }
void NMI_Handler(void){}
void HardFault_Handler(void){ while(1){} }
void MemManage_Handler(void){ while(1){} }
void BusFault_Handler(void){ while(1){} }
void UsageFault_Handler(void){ while(1){} }
void SVC_Handler(void){}
void DebugMon_Handler(void){}
void PendSV_Handler(void){}
