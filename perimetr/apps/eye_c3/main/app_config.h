#pragma once

/*
 * Глаз на ESP32-C3 + самая дешёвая фотоловушка.
 *
 * Алгоритм автора: PIR сработал -> C3 сразу шлёт тревогу Мозгу ->
 * ждёт, пока активность PIR полностью пропадёт, а ловушка в это время
 * пишет фото и видео -> отрубает питание ловушки -> неспеша передаёт
 * все новые файлы с SD Мозгу кусками -> возвращает питание -> спит.
 *
 * Пинов у C3 мало, карта честная:
 *  - пробуждение из глубокого сна: только GPIO0..5, поэтому PIR=3, тампер=4;
 *  - GPIO2,8,9 - strapping. GPIO8 отдан под CS карты: в покое CS высокий,
 *    это как раз то, что нужно strapping-пину при старте. GPIO9 - BOOT,
 *    он же кнопка привязки после старта. GPIO2 не трогаем;
 *  - GPIO18/19 - USB, не трогаем. GPIO20/21 - UART0, отданы под LED и ключ шины.
 */
#define EYE_PIR_GPIO        GPIO_NUM_3
#define EYE_TAMPER_GPIO     GPIO_NUM_4
#define EYE_BIND_GPIO       GPIO_NUM_9
#define EYE_LED_GPIO        GPIO_NUM_20

#define EYE_TRAP_POWER_GPIO GPIO_NUM_5   /* 1 = ловушка включена */
#define EYE_SD_POWER_GPIO   GPIO_NUM_1   /* 1 = SD питается от Глаза */
#define EYE_SD_BUS_EN_GPIO  GPIO_NUM_21  /* 1 = SPI-линии SD подключены к Глазу */

#define EYE_SD_SCK_GPIO     GPIO_NUM_6
#define EYE_SD_MOSI_GPIO    GPIO_NUM_7
#define EYE_SD_MISO_GPIO    GPIO_NUM_10
#define EYE_SD_CS_GPIO      GPIO_NUM_8

#define EYE_BATTERY_ADC_CHANNEL ADC_CHANNEL_0  /* GPIO0, делитель 1:2 */

/* Тишина PIR, после которой считаем, что активность закончилась.
 * Ловушка должна успеть дописать видео: ставь с запасом под свою модель. */
#define EYE_PIR_QUIET_MS       15000
/* Предел ожидания активности: вор не должен держать Глаз вечно. */
#define EYE_PIR_MAX_WAIT_MS    (10 * 60 * 1000)
#define EYE_TRAP_WRITE_WAIT_MS 3000
#define EYE_HEARTBEAT_S        (6 * 3600)
#define EYE_FILE_WINDOW        16
#define EYE_FILE_MAX_ROUNDS    5
/* Предел размера одного файла к передаче. Видео больше этого останется
 * на карте: по ESP-NOW оно шло бы часами и съело батареи. */
#define EYE_FILE_MAX_SIZE      (16 * 1024 * 1024)
