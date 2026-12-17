# Термоконтроллер: уроки ТЗ-1…ТЗ-10

Подробные уроки к первым этапам проекта. Общий план ТЗ-1…ТЗ-10 остаётся в
[`../TERMOKONTROLLER-TZ-1-10.md`](../TERMOKONTROLLER-TZ-1-10.md), здесь только
разбор, исправленная логика и проверка. Имя папки `tz1-tz2` историческое,
ссылки на неё не ломаются.

## Маршрут

1. [План обучения и линейная интерполяция](01-plan-i-interpolyaciya.md)
2. [ТЗ-1: вентилятор вкл/выкл](02-tz1-ventilyator-vkl-vykl.md)
3. [EMA: демпфер стрелки](02a-ema-dempfer.md)
4. [Oversampling против EMA](02b-oversampling-protiv-ema.md)
5. [ТЗ-2: ШИМ и рампа](03-tz2-shim-rampa.md)
6. [ТЗ-3: два датчика и отказоустойчивость](04-tz3-dva-datchika.md)
7. [ТЗ-4: PID-регулятор](05-tz4-pid.md)
8. [Настройка PID под задачу](05a-nastroyka-pid.md)
9. [ТЗ-5: нагреватель, вентилятор, клапан](06-tz5-split-range.md)
10. [Указатели, адрес массива DMA и касты](06a-ukazateli-dma-kasty.md)
11. [ТЗ-6: OLED SSD1306 и меню](07-tz6-oled-menu.md)
12. [ТЗ-7: Modbus RTU и RS485](08-tz7-modbus-rs485.md)
13. [ТЗ-8: Flash, настройки и bootloader](09-tz8-flash-settings-bootloader.md)
14. [ТЗ-9: CAN, два устройства](10-tz9-can.md)
15. [ТЗ-10: финал — ТАУ, автонастройка, FreeRTOS](11-tz10-tau-freertos.md)
16. [Примеры и тесты](examples/README.md)

Ключевые слова: NTC, ADC, scan, DMA, TIM6, EXTI, debounce, гистерезис, EMA,
oversampling, FAULT, интерполяция, PWM, рампа, slew-rate, расхождение
датчиков, деградация, PID, anti-windup, bumpless, split-range, deadband,
взаимная блокировка, указатель на указатель, decay, каст, OLED, SSD1306,
меню, setpoint, NVS, Modbus RTU, RS485, CRC, broadcast, exception,
t1.5, t3.5, DE, TC, терминатор, изоляция, DBANK, settings, поколение,
bootloader, recovery, A/B, подпись, FDCAN, арбитраж, bus-off, heartbeat,
FOPDT, autotune, Smith, feedforward, Kalman, FreeRTOS, watchdog.

Статус: чистая логика проверена host-тестами. Аппаратная приёмка этапов не
выполнена, поэтому этапы не отмечены закрытыми.
