#pragma once

/*
 * Глаз: ESP32-S3 + фотоловушка.
 *
 * Пины пробуждения обязаны быть RTC GPIO (0..21 на S3).
 * PIR и тампер оба активны высоким уровнем: ext1 умеет будить
 * по нескольким пинам только в одной полярности.
 * Тампер делай так: крышка закрыта = 0, открыли = 3.3V.
 */
#define EYE_PIR_GPIO        GPIO_NUM_4
#define EYE_TAMPER_GPIO     GPIO_NUM_5
#define EYE_BIND_GPIO       GPIO_NUM_21
#define EYE_LED_GPIO        GPIO_NUM_47

/* Управление питанием и шиной SD. См. docs/HARDWARE.md:
 * одних MOSFET по питанию мало, нужна изоляция сигнальных линий SD
 * аналоговым ключом/мультиплексором, иначе ловушка и S3 будут
 * питать друг друга через защитные диоды входов. */
#define EYE_TRAP_POWER_GPIO GPIO_NUM_6   /* 1 = ловушка включена */
#define EYE_SD_POWER_GPIO   GPIO_NUM_7   /* 1 = SD питается от Глаза */
#define EYE_SD_BUS_EN_GPIO  GPIO_NUM_15  /* 1 = SPI-линии SD подключены к Глазу */

#define EYE_SD_SCK_GPIO     GPIO_NUM_12
#define EYE_SD_MOSI_GPIO    GPIO_NUM_11
#define EYE_SD_MISO_GPIO    GPIO_NUM_13
#define EYE_SD_CS_GPIO      GPIO_NUM_10

#define EYE_BATTERY_ADC_CHANNEL ADC_CHANNEL_0  /* GPIO1, делитель 1:2 */

#define EYE_TRAP_WRITE_WAIT_MS 3000  /* ловушка дописывает JPEG на SD */
#define EYE_HEARTBEAT_S        (6 * 3600)
#define EYE_PHOTO_WINDOW       16    /* кусков между ожиданиями NACK */
#define EYE_PHOTO_MAX_ROUNDS   3
