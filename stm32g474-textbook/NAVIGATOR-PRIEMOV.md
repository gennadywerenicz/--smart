# Навигатор приёмов и методов обработки программного кода

Типичная ситуация: вентилятор щёлкает у порога 60 °C туда-сюда каждую
секунду. Ты точно знаешь, что приём существует, но не помнишь, как он
называется. (Гистерезис, раздел 2.) Или наоборот: задача понятна —
«сохранить настройки, чтобы пережили отключение питания», а куда
идти, непонятно. Для этого навигатор и сделан.

Это сквозной каталог по учебнику и урокам ТЗ-1…ТЗ-10. Здесь только
поиск: задача, симптом, тип данных, периферия и метод ведут в
существующий урок и код, содержимое уроков не дублируется. Таблицы
ниже — шпаргалка, читать их подряд не надо. Искать по странице:
Ctrl+F по слову симптома (`шумит`, `качается`, `завис`,
`переполнение`, `CRC`).

Состояние на момент составления: ТЗ-8, ТЗ-9, ТЗ-10 и модуль
`16-bare-metal-g474/` уже есть в дереве и включены ниже. Если позже
добавятся новые уроки, строку добавляют в таблицу методов и в поиск по
периферии, сам навигатор не переписывают.

## 1. Поиск по задаче

Знаешь, что надо сделать, но не знаешь, где это разобрано. Например:
«перевести код АЦП 2048 в температуру» или «обновить прошивку без
программатора». Ищи свою формулировку в левом столбце.

| Задача | Куда идти | Код/тесты |
|---|---|---|
| Начать прошивку с нуля, без CubeIDE | [16-bare-metal](16-bare-metal-g474/README.md), [алгоритм](00-start/ALGORITM-G474.md) | уроки 16, отдельного кода пока нет |
| Перевести код АЦП в температуру/величину | [интерполяция](15-priemy/01-interpolyaciya-cena-deleniya.md), [ТЗ-1](06-projects/termokontroller-tz/tz1-tz2/02-tz1-ventilyator-vkl-vykl.md) | `15-priemy/examples/`, `06-projects/.../examples/thermo_logic.c` |
| Считать без float, миллиградусы/промилле | [fixed-point](15-priemy/02-fixed-point.md) | `15-priemy/examples/priemy_logic.c` |
| Убрать шум датчика | [EMA/oversampling](15-priemy/03-ema-oversampling.md), [медиана/Калман](15-priemy/09-tau-dlya-mk.md) | `15-priemy/examples/`, `08-tracking-drive/examples/kalman.py` |
| Вкл/выкл без дребезга порога | [гистерезис](15-priemy/04-gisterezis-mertvaya-zona-fault.md) | `15-priemy/examples/` |
| Два датчика: среднее или максимум | [ТЗ-3](06-projects/termokontroller-tz/tz1-tz2/04-tz3-dva-datchika.md), [приём](15-priemy/05-srednee-maksimum-rampa.md) | `06-projects/.../examples/` |
| Плавный разгон/торможение выхода | [рампа slew-rate](06-projects/termokontroller-tz/tz1-tz2/03-tz2-shim-rampa.md) | `15-priemy/examples/` |
| Держать температуру/скорость точно | [PID](06-projects/termokontroller-tz/tz1-tz2/05-tz4-pid.md), [настройка](06-projects/termokontroller-tz/tz1-tz2/05a-nastroyka-pid.md), [PID/ТАУ подробно](15-priemy/10-pid-tau-podrobno/README.md) | `examples/tz4/`, `examples/tz10/`, `15-priemy/10-pid-tau-podrobno/examples/` |
| Нагреватель и вентилятор одним сигналом | [split-range](06-projects/termokontroller-tz/tz1-tz2/06-tz5-split-range.md) | `examples/tz5/` |
| Меню, кнопки, OLED | [ТЗ-6](06-projects/termokontroller-tz/tz1-tz2/07-tz6-oled-menu.md), [debounce](15-priemy/07-state-machine-debounce.md) | `examples/tz6/`, `14-logika-c/examples/` |
| Связь с ПК/панелью по RS485 | [Modbus RTU](06-projects/termokontroller-tz/tz1-tz2/08-tz7-modbus-rs485.md) | `examples/tz7/` |
| Сохранить настройки, пережить отключение питания | [ТЗ-8](06-projects/termokontroller-tz/tz1-tz2/09-tz8-flash-settings-bootloader.md), [хранение](12-hranenie-i-karty/01-hranenie-nvs.md) | `examples/tz8/` |
| Обновить прошивку без программатора | [bootloader/OTA](10-bootloader-ota/README.md), [ТЗ-8](06-projects/termokontroller-tz/tz1-tz2/09-tz8-flash-settings-bootloader.md) | `10-bootloader-ota/examples/`, `examples/tz8/` |
| Два устройства, шина, команды | [CAN ТЗ-9](06-projects/termokontroller-tz/tz1-tz2/10-tz9-can.md) | `examples/tz9/` |
| Самонастройка PID, ТАУ, FreeRTOS | [ТЗ-10](06-projects/termokontroller-tz/tz1-tz2/11-tz10-tau-freertos.md), [ТАУ-приёмы](15-priemy/09-tau-dlya-mk.md), [подробно](15-priemy/10-pid-tau-podrobno/README.md) | `examples/tz10/`, `15-priemy/10-pid-tau-podrobno/examples/` |
| Передать данные между ISR и задачей | [кольцевой буфер SPSC](14-logika-c/02-koltsevoy-bufer.md), [прерывания](03-interrupts/INTERRUPTS-G474.md) | `14-logika-c/examples/` |
| Пакет по UART/CAN/Modbus без мусора | [wire-format](14-logika-c/05-state-machine-shablon-modulya.md), [следящий привод](08-tracking-drive/README.md) | `14-logika-c/examples/`, `08-tracking-drive/examples/` |
| Не хватает RAM, стек, куча, PSRAM | [память](11-pamyat/README.md) | `11-pamyat/examples/` |
| Серво/следящий привод, цель в кадре | [08-tracking-drive](08-tracking-drive/README.md), [09 без ИИ](09-image-tracking-no-ai/README.md) | `08/09-*/examples/` |
| Мотор, FOC, силовая часть | [04-motors](04-motors-380v/README.md), [FOC-авто](04-motors-380v/foc-avto/README.md) | `04-motors-380v/foc-avto/examples/` |
| ESP32-S3 рядом с STM32 | [13 практика](13-esp-idf-praktika/README.md), [12 карты](12-hranenie-i-karty/README.md) | `13-esp-idf-praktika/examples/` |
| Edge AI без ложного «чисто» | [07-edge-ai](07-edge-ai/README.md) | `07-edge-ai/examples/` |

## 2. Поиск по симптому

Устройство уже собрано и ведёт себя странно: значение прыгает, реле
щёлкает, пакет принимается мусором. Здесь симптом → вероятная причина
→ приём. Причина названа вероятной честно: таблица подсказывает, куда
смотреть первым, а не ставит диагноз вместо осциллографа.

| Симптом | Вероятная причина | Приём/урок |
|---|---|---|
| Значение прыгает на ±1–2 кода АЦП | шум, нет dither | [oversampling/EMA](15-priemy/03-ema-oversampling.md) |
| EMA «застряла» и не доходит | целочисленное состояние без остатка | [EMA Q4/×100](15-priemy/03-ema-oversampling.md) |
| Реле/вентилятор щёлкает у порога | нет гистерезиса | [гистерезис](15-priemy/04-gisterezis-mertvaya-zona-fault.md) |
| Перегрев после долгого нагрева | integral windup | [anti-windup подробно](15-priemy/10-pid-tau-podrobno/03-anti-windup-derivative-setpoint.md), [ТЗ-4](06-projects/termokontroller-tz/tz1-tz2/05-tz4-pid.md) |
| ШИМ дёргается при смене задания | derivative kick | [D по измерению, b/c, рампа](15-priemy/10-pid-tau-podrobno/03-anti-windup-derivative-setpoint.md) |
| PID качается, амплитуда растёт | Kp велик / задержка L при малой tau | [устойчивость и диагностика](15-priemy/10-pid-tau-podrobno/06-ustoychivost-diagnostika-testy.md), [настройка](06-projects/termokontroller-tz/tz1-tz2/05a-nastroyka-pid.md) |
| Статическая ошибка, не доходит до задания | нет I или feedforward | [PID](15-priemy/06-pid-nastroyka.md), [feedforward](15-priemy/09-tau-dlya-mk.md) |
| Выход меняется рывком | нет рампы | [slew-rate](15-priemy/05-srednee-maksimum-rampa.md) |
| Кнопка срабатывает несколько раз | дребезг, debounce в ISR | [debounce опросом](15-priemy/07-state-machine-debounce.md) |
| Данные из ISR теряются/рвутся | голый volatile, флаг вместо буфера | [SPSC ring](14-logika-c/02-koltsevoy-bufer.md) |
| Пакет принимается мусором | struct ≠ wire-format, нет CRC/длины | [wire-format](14-logika-c/05-state-machine-shablon-modulya.md) |
| Modbus молчит/рвёт кадр | t3.5, DE по TXE вместо TC | [ТЗ-7](06-projects/termokontroller-tz/tz1-tz2/08-tz7-modbus-rs485.md) |
| CAN bus-off, ошибки растут | bit timing, терминаторы, уровни трансивера | [ТЗ-9](06-projects/termokontroller-tz/tz1-tz2/10-tz9-can.md) |
| Настройки слетают после питания | одна копия, нет CRC/поколения | [ТЗ-8](06-projects/termokontroller-tz/tz1-tz2/09-tz8-flash-settings-bootloader.md) |
| После обновления кирпич | один слот, стёрли до проверки образа | [OTA A/B](10-bootloader-ota/README.md) |
| HardFault, стек переполнен | большой буфер на стеке, рекурсия | [память](11-pamyat/01-osnovy-stek-kucha.md), [прерывания](03-interrupts/INTERRUPTS-G474.md) |
| DMA пишет мусор/старое значение | circular в одну переменную, CCM | [указатели/DMA](15-priemy/08-ukazateli-kasty-dma-fayly.md), [шины](11-pamyat/06-shiny-adresnoe-prostranstvo-g474.md) |
| Периферия не запускается | нет тактов RCC, AF не того пина | [bare-metal](16-bare-metal-g474/02-rcc-gpio-adc-tim.md) |
| Время «ломается» через 49 дней | переполнение uint32 мс | [время](14-logika-c/04-usloviya-cikly-vremya.md) |
| Цель трекинга теряется/прыгает | центроид всего кадра, нет ворот | [09 без ИИ](09-image-tracking-no-ai/README.md), [Калман](08-tracking-drive/README.md) |
| Модель ИИ говорит «чисто» при отказе | отказ смешан с пустым результатом | [07-edge-ai](07-edge-ai/README.md) |

## 3. Поиск по типу данных

На руках данные, а не задача: код АЦП `uint16_t`, поток отсчётов,
пакет в эфире, настройки во Flash. Для каждого типа есть свой метод
обработки — и свой способ всё испортить, если метод взять чужой.

| Данные | Метод | Где |
|---|---|---|
| Код АЦП `uint16_t` → физическая величина | таблица + линейная интерполяция, цена деления | [15/01](15-priemy/01-interpolyaciya-cena-deleniya.md) |
| Температура без float | миллиградусы `int32_t`, fixed-point, округление от нуля | [15/02](15-priemy/02-fixed-point.md) |
| Проценты ШИМ | промилле 0…1000, CCR от ARR+1 | [ТЗ-2](06-projects/termokontroller-tz/tz1-tz2/03-tz2-shim-rampa.md) |
| Поток отсчётов | EMA, oversampling, медиана, Калман | [15/03](15-priemy/03-ema-oversampling.md), [15/09](15-priemy/09-tau-dlya-mk.md) |
| События ISR → задача | SPSC ring, счётчик переполнений, atomic | [14/02](14-logika-c/02-koltsevoy-bufer.md) |
| Состояние устройства | enum + state machine в структуре | [14/05](14-logika-c/05-state-machine-shablon-modulya.md) |
| Конфиг/состояние | структуры, const, NULL-проверки, size_t count | [14/01](14-logika-c/01-struktury-massivy.md) |
| Пакет в эфире | явная LE-сериализация байтами, версия, длина, CRC | [14/05](14-logika-c/05-state-machine-shablon-modulya.md) |
| Настройки во Flash | запись с magic/версией/поколением/CRC, две копии | [ТЗ-8](06-projects/termokontroller-tz/tz1-tz2/09-tz8-flash-settings-bootloader.md) |
| Большие буферы/кадры | статика, пулы, PSRAM caps, не стек | [11-память](11-pamyat/README.md) |
| Указатели, массивы, касты | decay против &buf, шаг арифметики, padding | [15/08](15-priemy/08-ukazateli-kasty-dma-fayly.md), [11/05](11-pamyat/05-ukazateli-struktury.md) |
| Время и таймауты | `now-start`, переполнение, pdMS_TO_TICKS | [14/04](14-logika-c/04-usloviya-cikly-vremya.md) |

## 4. Поиск по периферии

Знаешь блок чипа, ищешь урок и код по нему: ADC, TIM, EXTI, FDCAN.
Удобно, когда схема уже нарисована и осталось оживить конкретный блок.

| Периферия | Урок | Код |
|---|---|---|
| RCC, GPIO, AF | [16/02](16-bare-metal-g474/02-rcc-gpio-adc-tim.md), [шпаргалка](00-start/elektronshik/02-shpargalka-g474.md) | `13-.../examples/adc_pa0_registers.c` |
| ADC, DMA, oversampling | [01-adc](01-adc/ADC-G474.md) | `01-adc/examples/` |
| TIM, ШИМ, энкодер, HRTIM | [02-timers](02-timers/TIMERS-G474.md), [04-motors](04-motors-380v/INVERTER-380V-G474.md) | `02-timers/examples/` |
| EXTI, NVIC, SysTick | [03-interrupts](03-interrupts/INTERRUPTS-G474.md), [16/03](16-bare-metal-g474/03-i2c-usart-nvic.md) | `03-interrupts/examples/` |
| USART/UART | [16/03](16-bare-metal-g474/03-i2c-usart-nvic.md), [08 привод](08-tracking-drive/README.md) | `08-tracking-drive/examples/` |
| I2C, OLED | [ТЗ-6](06-projects/termokontroller-tz/tz1-tz2/07-tz6-oled-menu.md) | `examples/tz6/` |
| RS485, Modbus | [ТЗ-7](06-projects/termokontroller-tz/tz1-tz2/08-tz7-modbus-rs485.md) | `examples/tz7/` |
| FDCAN | [ТЗ-9](06-projects/termokontroller-tz/tz1-tz2/10-tz9-can.md) | `examples/tz9/` |
| Flash, bootloader | [10-OTA](10-bootloader-ota/README.md), [ТЗ-8](06-projects/termokontroller-tz/tz1-tz2/09-tz8-flash-settings-bootloader.md) | `10-.../examples/`, `examples/tz8/` |
| FreeRTOS | [ТЗ-10](06-projects/termokontroller-tz/tz1-tz2/11-tz10-tau-freertos.md), [03](03-interrupts/INTERRUPTS-G474.md) | `examples/tz10/` |
| ESP32-S3: ADC/SPI/ESP-NOW/NVS | [13](13-esp-idf-praktika/README.md), [12](12-hranenie-i-karty/README.md) | `13-.../examples/` |
| Камера/изображение | [09](09-image-tracking-no-ai/README.md), [05-scope](05-scope/README.md) | `09-.../examples/` |

## 5. Таблица приёмов: когда применять, когда нельзя

Главная таблица навигатора. У каждого приёма две стороны: EMA отлично
гладит шум датчика — и отлично прячет аварию, если повесить её на
защитный сигнал. Смотри оба столбца, не только «когда применять».

| Приём | Когда применять | Когда нельзя/риск | Урок | Код/тесты |
|---|---|---|---|---|
| Линейная интерполяция | монотонная таблица, малый отрезок | экстраполяция за таблицу, немонотонность | [15/01](15-priemy/01-interpolyaciya-cena-deleniya.md) | `15-priemy/examples/` |
| Fixed-point | нет FPU/детерминизм, миллиединицы | переполнение произведения, потеря остатка | [15/02](15-priemy/02-fixed-point.md) | `15-priemy/examples/` |
| EMA | сглаживание потока, известная tau | аварийный сигнал, редкие замеры с большим K | [15/03](15-priemy/03-ema-oversampling.md) | `15-priemy/examples/` |
| Oversampling | шум/dither, лишние биты | одинаковые коды, коррелированная помеха 50 Гц | [15/03](15-priemy/03-ema-oversampling.md) | `15-priemy/examples/` |
| Медиана | одиночные выбросы | нужна фаза/быстрый отклик без задержки | [15/09](15-priemy/09-tau-dlya-mk.md) | урок |
| Калман | модель движения + шум измерения | нет модели, Q/R с потолка | [08](08-tracking-drive/README.md), [15/09](15-priemy/09-tau-dlya-mk.md) | `08-.../examples/kalman.py` |
| Гистерезис | пороговое вкл/выкл | точное регулирование без зоны | [15/04](15-priemy/04-gisterezis-mertvaya-zona-fault.md) | `15-priemy/examples/` |
| FAULT-счётчики | вход/выход аварии сериями замеров | маскировать аварию кнопкой/фильтром | [ТЗ-1](06-projects/termokontroller-tz/tz1-tz2/02-tz1-ventilyator-vkl-vykl.md) | `examples/thermo_logic.c` |
| Среднее датчиков | соизмеримые точки измерения | защита: нужен максимум | [ТЗ-3](06-projects/termokontroller-tz/tz1-tz2/04-tz3-dva-datchika.md) | `examples/` |
| Рампа slew-rate | ограничить скорость выхода | авария требует мгновенного действия | [ТЗ-2](06-projects/termokontroller-tz/tz1-tz2/03-tz2-shim-rampa.md) | `15-priemy/examples/` |
| PID + anti-windup | точное удержание, известная dt | большое L/tau без модели | [подробно](15-priemy/10-pid-tau-podrobno/README.md), [ТЗ-4](06-projects/termokontroller-tz/tz1-tz2/05-tz4-pid.md) | `15-priemy/10-pid-tau-podrobno/examples/`, `examples/tz4/` |
| D по измерению + фильтр D | скачки задания, шум АЦП | фильтр съедает нужную скорость | [подробно 03](15-priemy/10-pid-tau-podrobno/03-anti-windup-derivative-setpoint.md) | `15-priemy/10-pid-tau-podrobno/examples/` |
| Feedforward | известна установившаяся мощность/возмущение | K/ambient неизвестны, PID урезали множителем | [подробно 04](15-priemy/10-pid-tau-podrobno/04-struktury-feedforward-cascade-smith-split.md) | `15-priemy/10-pid-tau-podrobno/examples/` |
| Smith predictor | большое L/tau, модель снята | модель неточна, возмущения не видны | [подробно 04](15-priemy/10-pid-tau-podrobno/04-struktury-feedforward-cascade-smith-split.md) | `15-priemy/10-pid-tau-podrobno/examples/` |
| Каскадный PID | быстрый внутренний контур тока/мощности | нет датчика внутреннего контура | [подробно 04](15-priemy/10-pid-tau-podrobno/04-struktury-feedforward-cascade-smith-split.md) | `15-priemy/10-pid-tau-podrobno/examples/` |
| Автонастройка релейная/step | объект можно качать или step-тест разрешён | перегрев недопустим, нет лимитов/отмены | [подробно 05](15-priemy/10-pid-tau-podrobno/05-autotune-filtry.md), [ТЗ-10](06-projects/termokontroller-tz/tz1-tz2/11-tz10-tau-freertos.md) | `examples/tz10/autotune.c`, `15-priemy/10-pid-tau-podrobno/examples/` |
| Симулятор FOPDT + разбор CSV-лога | проверить настройку/autotune на модели, метрики IAE/перелёт/установление | модель не заменяет стенд, одна рабочая точка | [подробно 07](15-priemy/10-pid-tau-podrobno/07-simulyator-i-razbor-loga.md) | `15-priemy/10-pid-tau-podrobno/examples/` |
| Split-range | один сигнал, два выхода | одновременная работа выходов опасна без блокировки | [ТЗ-5](06-projects/termokontroller-tz/tz1-tz2/06-tz5-split-range.md) | `examples/tz5/` |
| State machine | режимы, меню, протокол | логика одним if без состояний/таймаутов | [14/05](14-logika-c/05-state-machine-shablon-modulya.md) | `14-logika-c/examples/` |
| Debounce опросом | кнопки, концевики | защита, требующая мгновенной реакции | [15/07](15-priemy/07-state-machine-debounce.md) | `14-logika-c/examples/` |
| SPSC ring | ISR → задача, поток байт/отсчётов | несколько производителей без защиты | [14/02](14-logika-c/02-koltsevoy-bufer.md) | `14-logika-c/examples/` |
| Wire-format + CRC | любой пакет в эфире/Flash | передача struct как есть | [14/05](14-logika-c/05-state-machine-shablon-modulya.md) | `14-logika-c/examples/` |
| Две копии настроек | питание может пропасть при записи | одна страница, CRC по padding | [ТЗ-8](06-projects/termokontroller-tz/tz1-tz2/09-tz8-flash-settings-bootloader.md) | `examples/tz8/` |
| OTA A/B + mark-valid | обновление в поле | один слот, mark-valid до самопроверки | [10](10-bootloader-ota/README.md) | `10-.../examples/` |
| Heartbeat/offline по возрасту | CAN/Modbus команды и данные | считать старые данные свежими | [ТЗ-9](06-projects/termokontroller-tz/tz1-tz2/10-tz9-can.md) | `examples/tz9/` |
| Статика/пулы вместо malloc | быстрый цикл, ЭБУ, детерминизм | размер неизвестен и нет лимита | [11](11-pamyat/README.md) | `11-pamyat/examples/` |
| Bare-metal по RM | нет CubeIDE, нужен контроль | копировать регистры другого чипа (F103≠G474) | [16](16-bare-metal-g474/README.md) | уроки 16 |

## 6. Как пользоваться

Три правила, и навигатор не превратится в ещё один учебник внутри
учебника:

1. Симптом известен — раздел 2. Задача известна — раздел 1.
2. Из урока брать механизм и границы, из `examples/` — чистую логику и
   host-тесты, пины/AF/пороги задавать своим проектом.
3. Новый материал добавлять строкой сюда и уроком в свой модуль, а не
   копией текста в навигатор.
