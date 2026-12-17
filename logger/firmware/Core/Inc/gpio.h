#ifndef GPIO_H
#define GPIO_H
#include "stm32g4xx_hal.h"
/* ============================================================
 * Все пины в одном месте. Карта проверена на конфликты
 * STM32G474RE / Nucleo-64:
 * - PA11/PA12 отданы USB, поэтому FDCAN1 НЕ на них (частая ошибка),
 *   а на PB8/PB9. PB8 - также BOOT0: при старте на нем не должно
 *   быть высокого уровня от трансивера, иначе уйдет в загрузчик;
 *   RX трансивера в покое высокий - на Nucleo проверить перемычку
 *   BOOT0 и при необходимости ставить инвертор/подтяжку, см. docs.
 * - PA5 - бортовой LED Nucleo (LD2), SPI на него НЕ вешаем.
 * - PB3/PB4 - JTAG (SWO/JTRST), SWD на PA13/PA14 сохраняется.
 * - PC13 - кнопка Nucleo, PC4/PC5 - USART1 (RS485).
 * ============================================================ */
/* FDCAN1: силовая/диагностическая шина */
#define CAN1_RX_PORT GPIOB
#define CAN1_RX_PIN  GPIO_PIN_8
#define CAN1_TX_PORT GPIOB
#define CAN1_TX_PIN  GPIO_PIN_9
#define CAN1_EN_PORT GPIOC   /* EN/STB трансивера, подтяжка вниз = TX запрещен */
#define CAN1_EN_PIN  GPIO_PIN_6
/* FDCAN2: кузовная */
#define CAN2_RX_PORT GPIOB
#define CAN2_RX_PIN  GPIO_PIN_12
#define CAN2_TX_PORT GPIOB
#define CAN2_TX_PIN  GPIO_PIN_13
#define CAN2_EN_PORT GPIOC
#define CAN2_EN_PIN  GPIO_PIN_7
/* FDCAN3: зарядная */
#define CAN3_RX_PORT GPIOB
#define CAN3_RX_PIN  GPIO_PIN_4
#define CAN3_TX_PORT GPIOB
#define CAN3_TX_PIN  GPIO_PIN_3
#define CAN3_EN_PORT GPIOC
#define CAN3_EN_PIN  GPIO_PIN_8
/* АЦП */
#define ADC_HALL_PIN   GPIO_PIN_0  /* PA0 ADC1_IN1 */
#define ADC_V12_PIN    GPIO_PIN_1  /* PA1 ADC1_IN2 */
/* Стенд, фазы: токи PB0/PB1/PC0, напряжения PC1/PC2/PC3.
 * Точные номера каналов АЦП сверить с даташитом своей ревизии
 * в CubeMX перед разводкой платы стенда. */
#define ADC_IA_PIN GPIO_PIN_0  /* PB0 */
#define ADC_IB_PIN GPIO_PIN_1  /* PB1 */
#define ADC_IC_PIN GPIO_PIN_0  /* PC0 */
#define ADC_UA_PIN GPIO_PIN_1  /* PC1 */
#define ADC_UB_PIN GPIO_PIN_2  /* PC2 */
#define ADC_UC_PIN GPIO_PIN_3  /* PC3 */
/* I2C2 ADXL345 */
#define I2C_SCL_PORT GPIOA
#define I2C_SCL_PIN  GPIO_PIN_9
#define I2C_SDA_PORT GPIOA
#define I2C_SDA_PIN  GPIO_PIN_8
/* 1-Wire DS18B20 */
#define ONEWIRE_PORT GPIOB
#define ONEWIRE_PIN  GPIO_PIN_2
/* RS485: USART1 PC4/PC5, направление PB10 */
#define RS485_DE_PORT GPIOB
#define RS485_DE_PIN  GPIO_PIN_10
/* SD опция: SPI3 PC10/PC11/PC12, CS PB7 (PA5 не трогаем) */
#define SD_CS_PORT GPIOB
#define SD_CS_PIN  GPIO_PIN_7
/* Кнопка и LED Nucleo */
#define BTN_PORT GPIOC
#define BTN_PIN  GPIO_PIN_13
#define LED_PORT GPIOA
#define LED_PIN  GPIO_PIN_5
#endif
