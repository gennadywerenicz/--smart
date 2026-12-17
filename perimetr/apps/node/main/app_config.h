#pragma once

/*
 * Узел: ESP32-C3, 5 входов / 5 выходов.
 *
 * Пинов у C3 мало, поэтому честно про конфликты:
 *  - GPIO2, GPIO8, GPIO9 - strapping, на входы/выходы не вешаем;
 *    GPIO9 - кнопка BOOT, она же кнопка привязки после старта.
 *  - GPIO18/19 - native USB, не трогаем.
 *  - GPIO20/21 - UART0. Используем как выходы, консоль при этом
 *    остаётся на USB Serial/JTAG.
 *  - GPIO0/1 могут быть заняты часовым кварцем на части плат:
 *    проверяй свою плату, прежде чем вешать туда выходы 4 и 5.
 *
 * Выходы идут через ULN2003 на реле. ULN2003 - это драйвер реле,
 * а не силовая часть: ТЭН, насос и ворота коммутирует реле/контактор
 * с предохранителем и гальванической развязкой, а не транзистор Узла.
 */
#define NODE_IN_GPIOS   {GPIO_NUM_3, GPIO_NUM_4, GPIO_NUM_5, GPIO_NUM_6, GPIO_NUM_7}
#define NODE_OUT_GPIOS  {GPIO_NUM_10, GPIO_NUM_20, GPIO_NUM_21, GPIO_NUM_0, GPIO_NUM_1}
#define NODE_BIND_GPIO  GPIO_NUM_9
#define NODE_IO_COUNT   5
