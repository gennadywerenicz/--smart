# Примеры ТЗ-1…ТЗ-10

## Сначала картина

Здесь лежит чистая логика всех этапов без HAL: её можно скомпилировать и
прогнать на обычном компьютере, не дожидаясь платы. Логика отвечает за
решения — пороги, фильтры, PID, протокол, — а железо (ADC, DMA, UART, ШИМ)
остаётся снаружи и подключается на плате по критериям уроков.

**Что делаем.** Собираем host-тесты командами ниже и смотрим, что все
проходят. Например, тест ТЗ-4 проверяет: PV 60 °C, SP 55 °C, Kp 50
промилле/градус, bias 200 — выход 450 промилле. Цифра из урока совпала с
кодом, значит урок не врёт.

**Что увидим.** Зелёные тесты чистой логики. Это не аппаратная приёмка:
на железе не проверялось, и этапы от этого закрытыми не становятся.

## Что где лежит

- `thermo_logic.h/.c` — чистая логика без HAL: таблица NTC и интерполяция,
  EMA с Q8/Q4-состоянием, oversampling, гистерезис и FAULT ТЗ-1, карта
  температура→ШИМ, линейная рампа и CCR ТЗ-2, два датчика с расхождением и
  деградацией ТЗ-3.
- `test_thermo_logic.c` — host-тесты ТЗ-1…ТЗ-3.
- `tz4/pid.h/.c` — fixed-point PID: знак охлаждения/нагрева, dt в Ki/Kd,
  D по измерению с фильтром, anti-windup, bumpless tracking.
- `tz4/app.h/.c` — приложение ТЗ-4: forced с таймаутом, защита по максимуму
  главнее forced, debounce кнопки вне ISR, флаги FAULT отдельно от режима.
- `tz4/test_tz4.c` — host-тесты PID и приложения.
- `tz5/split_range.h/.c` — split-range ТЗ-5: deadband с гистерезисом,
  взаимная блокировка с выдержкой, рампы, клапан, безопасный FAULT.
- `tz5/test_tz5.c` — host-тесты split-range и семантики указателей/массива.
- `tz6/menu.h/.c` — меню ТЗ-6: debounce опросом, длинные нажатия и
  комбинации, редактирование setpoint с save/cancel, manual с таймаутом.
- `tz6/test_tz6.c` — host-тесты меню.
- `tz7/modbus_rtu.h/.c` — чистая логика Modbus RTU slave ТЗ-7: карта
  регистров, 0x03/0x06/0x10, exception, broadcast, атомарная запись,
  CRC и тайминги t1.5/t3.5.
- `tz7/test_tz7.c` — host-тесты протокола.
- `tz8/settings_record.h/.c` — запись настроек 32 байта, две копии,
  поколение, CRC32, валидация диапазонов.
- `tz8/boot_proto.h/.c` — recovery-bootloader протокол: манифест, пакеты
  по offset, повторы, двухфазный commit после записи Flash.
- `tz8/flash_sender.py` — отправитель образа с повторами и `--self-test`
  без железа; pyserial нужен только для реальной отправки.
- `tz8/test_tz8.c` — host-тесты настроек и boot-протокола.
- `tz9/can_app_logic.h/.c` — кодек CAN данных/команд, свежесть по
  counter/timeout, расчёт bit timing от kernel clock.
- `tz9/test_tz9.c` — host-тесты CAN-логики.
- `tz10/autotune.h/.c` — релейная автонастройка с лимитами/отменой,
  оценка FOPDT по step-тесту.
- `tz10/pid_advanced.h/.c` — модель с ambient offset, feedforward,
  Smith predictor, Kalman температура/скорость.
- `tz10/test_tz10.c` — host-тесты на учебной модели, не на железе.

## Проверка

Запускать из этой папки (`examples/`):

```sh
gcc -std=c11 -Wall -Wextra -Werror thermo_logic.c test_thermo_logic.c -o /tmp/test_thermo_logic
/tmp/test_thermo_logic
gcc -std=c11 -Wall -Wextra -Werror thermo_logic.c tz4/pid.c tz4/app.c tz4/test_tz4.c -o /tmp/test_tz4
/tmp/test_tz4
gcc -std=c11 -Wall -Wextra -Werror tz5/split_range.c tz5/test_tz5.c -o /tmp/test_tz5
/tmp/test_tz5
gcc -std=c11 -Wall -Wextra -Werror tz6/menu.c tz6/test_tz6.c -o /tmp/test_tz6
/tmp/test_tz6
gcc -std=c11 -Wall -Wextra -Werror tz7/modbus_rtu.c tz7/test_tz7.c -o /tmp/test_tz7
/tmp/test_tz7
gcc -std=c11 -Wall -Wextra -Werror tz8/settings_record.c tz8/boot_proto.c tz8/test_tz8.c -o /tmp/test_tz8
/tmp/test_tz8
python3 tz8/flash_sender.py --self-test
gcc -std=c11 -Wall -Wextra -Werror tz9/can_app_logic.c tz9/test_tz9.c -o /tmp/test_tz9
/tmp/test_tz9
gcc -std=c11 -Wall -Wextra -Werror tz10/autotune.c tz10/pid_advanced.c tz10/test_tz10.c -lm -o /tmp/test_tz10
/tmp/test_tz10
```

## Тонкости

Аппаратная часть ADC/DMA/EXTI/UART/RS485/PWM/OLED/Flash/CAN в эти файлы не входит и
проверяется на плате по критериям уроков. Драйвер SSD1306 и шрифт — TODO
отдельного слоя, см. урок ТЗ-6. Прошедшие host-тесты означают «логика
считает как задумано», а не «устройство работает»: на железе не проверялось.
