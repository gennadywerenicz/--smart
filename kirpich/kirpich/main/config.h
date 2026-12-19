/* Все пины и пороги кирпича в одном месте. Менять под свою плату здесь. */
#pragma once

#define BRICK_ID            1        /* номер кирпича, у каждого свой */
#define PIN_MOISTURE_ADC    2        /* GPIO2, АЦП ёмкостного датчика влажности */
#define PIN_BATTERY_ADC     3        /* GPIO3, АЦП батареи через делитель 1:2 */
#define PIN_DS18B20         4        /* GPIO4, температура почвы, подтяжка 4.7 кОм к 3.3 В */
#define PIN_I2C_SDA         5        /* SHT31 температура/влажность воздуха */
#define PIN_I2C_SCL         6
#define SHT31_ADDR          0x44

#define SLEEP_SECONDS       300      /* спим 5 минут, меряем, шлём, спим */
#define ESPNOW_CHANNEL      1        /* тот же канал, что у базы и роутера */

/* Калибровка влажности под свою почву: сырое АЦП в сухой и в мокрой земле.
 * Проценты относительные, не лабораторные. */
#define MOISTURE_RAW_DRY    2800
#define MOISTURE_RAW_WET    1200

/* MAC базы. Узнать из лога базы при первом запуске и вписать сюда.
 * Пока нули — шлём broadcast, база примет, но в поле так не оставлять. */
static const unsigned char BASE_MAC[6] = {0, 0, 0, 0, 0, 0};
