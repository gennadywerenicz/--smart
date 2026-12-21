# Учебник разработки на STM32G474

Идея и исходники: Геннадий Веренич (Gennady Werenicz).
Представь обычную первую задачу: датчик нагрелся до 60 °C — вентилятор
включился, остыл до 55 °C — выключился, провод датчика оборвался —
вентилятор включён и горит авария, а не тишина. Пять строчек логики.
А вокруг них — опора ADC, время выборки, дребезг кнопки, безопасное
состояние при сбросе и вопрос, почему код ADC прыгает на ±3. Вот про
этот «вокруг» и учебник: как довести устройство от идеи до вещи,
которая не врёт и не дёргается.

Это общий учебник для любого уровня: от первого рабочего устройства до
трёхфазного привода. Без Arduino: HAL, LL и регистры через CMSIS-имена
вида `TIM1->CR1` — компилятор проверит имя, а адрес цифрами перепутаешь
молча и надолго.

## Как читать

Не обязательно подряд, как роман. Три способа, все честные:

1. **С нуля и по порядку** — модуль 00 (метод), потом 01–03 (ADC,
   таймеры, прерывания), практика — тренировочный проект ТЗ-1…ТЗ-10
   в модуле 06. Каждый следующий модуль опирается на предыдущий.
2. **По задаче** — «нужен ШИМ», «ADC шумит», «кнопка срабатывает три
   раза». Тогда сразу в нужный модуль или в
   [навигатор приёмов](NAVIGATOR-PRIEMOV.md): там поиск по задаче,
   симптому, типу данных и периферии.
3. **Как справочник** — шпаргалки и таблицы в модулях для того и лежат,
   чтобы подсматривать. Зубрить регистры не надо, надо знать, где
   смотреть и что проверить прибором.

Внутри модулей порядок один: сначала простая картина и пример с
цифрами, потом механизм и формула, потом код, в конце — тонкости и
типичные ошибки. Если пример с цифрами понятен, формула уже не страшна:
она просто записывает тот же пример коротко.

Что где дальше по номерам, коротко. Модули 00–03 — база: метод, ADC,
таймеры, прерывания. 04 — трёхфазный привод 380/400 В и FOC, 05 —
учебный осциллограф на ADC и его честные границы, 06 — тренировочный
проект ТЗ-1…ТЗ-10. Дальше надстройки по интересам: 07 — Edge AI рядом
с устройством (обучение без утечки, единый интерфейс моделей,
безопасный отказ), 08 — следящий привод (серво на регистрах, протокол
с CRC, Калман и PID), 09 — обработка изображений без ИИ (трекинг
цветного пятна на верхнем уровне и на самом G474), 10 — bootloader и
OTA (слоты A/B, две копии bootinfo, pending/mark-valid, откат на
Nucleo без внешней Flash, OTA по воздуху через ESP32-S3 шлюз).

Модули 11–46 — «второй этаж», который нужен всем, но не в первый день:
11 — память (стек, куча, PSRAM ESP32-S3, секции и линкер STM32,
автомобильные ЭБУ), 12 — хранение и карты возможностей (NVS, ESP32-S3,
G474, SDMMC против SPI slave), 13 — практика поиска (ESP-IDF
examples/.h/REQUIRES, устройство проектов ESP-IDF и STM32G474,
CubeG4/RM0440, HAL→LL→регистры на ADC), 14 — логика на C (структуры,
массивы, SPSC ring, стек, условия, время, enum/state machine, шаблон
модуля), 15 — сборник приёмов из ТЗ-1…ТЗ-6 (интерполяция и цена
деления, fixed-point, EMA, oversampling, гистерезис, FAULT, рампа,
PID, debounce, DMA), 16 — bare-metal без CubeIDE (документы, лист
регистров, startup, linker, сборка, прошивка, источники алгоритмов),
17 — JTAG, SWD, загрузка и отладка (зонды, OpenOCD/GDB, SWO/ITM и ETM,
ROM-загрузчики UART/DFU, RDP и option bytes, восстановление платы,
отладка без отладчика), 18 — импульсные источники питания (выбор
топологии, buck/boost/SEPIC, flyback/forward, push-pull/полумост/мост/LLC,
PFC и чопперы, сердечники и обмотки, снабберы и EMI, драйверы IGBT/SiC/GaN
и desat, первый запуск без дыма), 19 — операционные усилители
(идеальный и реальный ОУ, базовые схемы, дифференциальный и
инструментальный подробно, активные фильтры Саллен-Ки/MFB и антиалиасный
перед АЦП, компаратор и Шмитт, генераторы, питание, устойчивость,
защита и выбор ОУ по задаче), 20 — RF/ВЧ практика (дБ и дБм, КСВ и
согласование, антенны и keepout, кабели, бюджет радиолинка и выбор
LoRa/Wi-Fi/BLE/ESP-NOW, фильтры и экранирование, NanoVNA и настройка на
столе, S-параметры и диаграмма Смита справкой, где искать глубже), 21 — схемотехника
аналоговых устройств (общий принцип переходов, токи покоя и напряжения,
выбор рабочей точки, ОЭ/ОБ/ОК таблицей, антенный усилитель на ОБ, полевые
ОИ/ОЗ/ОС и крутизна, типовые задачи ОЭ+ОК и ОБ+ОК, погрешность практики),
22 — электропривод для практики (нагрузка и выбор мотора по пику/RMS/скорости,
каскад ток/скорость/позиция формулами от J и Kt, трапеция/S-кривая и
feedforward, резонанс и люфт, ДПТ/шаговик/асинхронный V/f, I²t и тормозной
резистор), 23 — батарея и сон (бюджет тока и заряд за цикл, режимы сна
STM32/ESP32, выбор батареи и холод, зарядка CC/CV и защита, измерение
заряда, солнечная панель, пример «Кирпича» цифрами), 24 — KiCad и своя
плата (схема и футпринты по даташиту, стек 2/4 слоя и правила фабрики,
Gerber/BOM/CPL и заказ, монтаж и первое включение от ЛБП), 25 — периферия
вокруг МК (каталог по семействам: энкодеры и ввод, датчики, экраны,
шаговики/сервы/реле, платы расширения; выбор по интерфейсу, уровням,
адресам и токам, подключение и код-паттерны), 26 — база электроники
с нуля (компоненты, расчёт, проверка), 27 — приложение на Python
ПК–МК (RS485 через pyserial, Ethernet TCP/UDP, терминал и окно
tkinter, обзор протоколов, код с двух сторон и симулятор), 28 — что
вокруг кода (Git с откатом и ветками, CI локальный и GitHub Actions,
хост-тесты и HIL, лог-чёрный ящик, бюджет цифрами, сдача проекта),
29 — работа с ИИ и локальной моделью (параметры генерации, задание
кусками, RAG на SQLite FTS5, SearXNG в Docker, агент база+поиск+модель,
протокол need_* и проверка ответов скриптом), 30 — базы данных
(полный скелет по ТЗ Вояк: модель, нормализация, индексы, транзакции,
SQLite и PostgreSQL на Debian, NoSQL и выбор; плюс API с кодом для
копипаста: драйверы, параметры, пул, COPY, миграции, тесты),
31 — контейнеры и их API (Docker и Podman, образ и Dockerfile,
сети и тома, compose стеком, управление из Python по сокету,
Debian-файлы, quadlet, диагностика и бэкап томов), 32 —
виртуализация (KVM/QEMU, VirtualBox, VMware, LXC/Incus, проброс и
снимки), 33 — хранение, память, файловые системы и загрузчики
(RAID/LVM/LUKS, UEFI/GRUB, бэкап, NAS, SSH, безопасность), 34 —
серверные технологии (nginx/Apache, прокси, TLS, systemd, логи и
развёртывание).

Модули 35–46 — кирпичи сборки систем целиком: 35 — сборка системы
(архитектура, контракты, версии, provisioning, время, офлайн,
обновление парка, деградация), 36 — пользовательский интерфейс
(веб-UI, дашборды, PWA, LVGL, мобильный клиент), 37 — видео
(RTSP/ONVIF/ffmpeg, запись по движению, архив), 38 — встраиваемый
Linux (Debian/Buildroot/Yocto/OpenWrt, device tree, read-only,
watchdog, A/B), 39 — безопасность устройств и системы (угрозы,
роли, mTLS, provisioning ключей, secure boot, отзыв), 40 —
наблюдаемость и эксплуатация (Prometheus/Grafana, алерты, очереди,
Ansible, SLO, runbook), 41 — промышленная автоматика (ПЛК/SCADA/HMI,
CANopen, Modbus TCP, OPC UA, поле 4–20 мА, шкаф, безопасность машин,
ретрофит), 42 — радио и связь глубже (USB-устройство, Ethernet на МК,
LTE/NB-IoT, GNSS, Zigbee/Thread/Matter/LoRaWAN, выбор канала), 43 —
DSP и сигналы (FFT/CMSIS-DSP, окна, биквады, Q15, I2S, DCMI), 44 —
тепло, механика и корпус (радиаторы, вентиляция, кабель, IP,
вибрация, материалы), 45 — энергетика объекта (солнце, инвертор,
аккумулятор, генератор и АВР, ИБП, окупаемость), 46 — метрология и
калибровка (погрешности, точки, эталоны, неопределённость, протокол).

## Навигатор приёмов

Знаешь симптом, но не знаешь, как называется приём? Вентилятор щёлкает
у порога, EMA «застряла», настройки слетают после отключения питания —
с этим сюда: [NAVIGATOR-PRIEMOV.md](NAVIGATOR-PRIEMOV.md). Это сквозной
каталог по учебнику и урокам ТЗ-1…ТЗ-10: задача, симптом, тип данных,
периферия и метод ведут в существующий урок и код, содержимое уроков
не дублируется.

## Дерево

Карта папок целиком — чтобы видеть, что вообще есть, и не искать файл
вслепую. Читать дерево не надо, оно для ориентации.

```
stm32g474-textbook/
  README.md                  эта карта
  00-start/                  метод: алгоритм, словарь, чек-листы
    ALGORITM-G474.md
    elektronshik/            маршрут электронщика: мотор+АВР, шпаргалка, расчёты
      README.md              индекс раздела
      01-marshrut-motor-avr.md
      02-shpargalka-g474.md
      03-raschety.md
      examples/              калькулятор расчётов и тесты
  01-adc/                    ADC: от первого замера до dual и осциллографа
    ADC-G474.md
    examples/adc_g474_example.c
  02-timers/                 таймеры, ШИМ, энкодер, моторы низкого напряжения
    TIMERS-G474.md
    examples/timers_g474_example.c
  03-interrupts/             прерывания: кнопка, UART, NVIC, FreeRTOS, HardFault
    INTERRUPTS-G474.md
    examples/interrupts_g474_example.c
  04-motors-380v/            трёхфазный привод 380/400 В, HRTIM, DMA burst, защиты
    INVERTER-380V-G474.md
    foc-avto/                FOC для авто, мотор с разборки: индекс, fail-safe,
                             математика+код, автоидентификация, ограничения/тесты
    examples/inverter_timers_advanced_example.c
  05-scope/                  учебный осциллограф на ADC: границы и схема
    README.md
  06-projects/
    termokontroller-tz/      тренировочный проект ТЗ-1…ТЗ-10
      tz1-tz2/               уроки ТЗ-1…ТЗ-10, интерполяция, тесты логики
  07-edge-ai/                Edge AI: обучение, интерфейс, безопасный отказ
    README.md
    examples/                Python: интерфейс, vision, audio TFLite,
                             слой решения, главный цикл, тесты
  08-tracking-drive/         следящий привод: G474 серво, UART seq+CRC,
    README.md                watchdog/fail-safe, Калман, PID
    examples/                C на регистрах + Python верхнего уровня, тесты
  09-image-tracking-no-ai/   изображения без ИИ: трекинг пятна HSV/OpenCV
    README.md                и C на G474, камера без DCMI, калибровка
    examples/                Python OpenCV + C трекер пятна, тесты
  10-bootloader-ota/         bootloader/OTA: A/B, bootinfo, откат, UART
    README.md                DBANK, mark-valid, подпись против CRC
    examples/                C логика+HAL скелеты, linker scripts, тесты
  11-pamyat/                 память: стек, куча, malloc/new, PSRAM,
    README.md                индекс и ключевые слова поиска
    01-osnovy-stek-kucha.md  база: статика, утечки, фрагментация, пулы
    02-esp32s3-psram.md      SRAM/кэш, heap_caps, стеки задач, DMA
    03-stm32-linker.md       секции, CCM, линкер, внешняя память
    04-avtomobilnye-ecu.md   MISRA, AUTOSAR, ECC, lockstep, NVRAM
    05-ukazateli-struktury.md указатели, padding, список, кольцо PSRAM
    06-shiny-adresnoe-prostranstvo-g474.md I/D/S-bus, BusMatrix, AHB/APB
    examples/                пул, указатели/список, карта адресов, тесты
  12-hranenie-i-karty/       хранение и карты: NVS, ESP32-S3, G474, SD
    README.md                индекс и ключевые слова поиска
    01-hranenie-nvs.md       три лица NVS, выбор хранилища
    02-karta-esp32s3.md      карта возможностей ESP32-S3, IDF 5.x
    03-karta-stm32g474.md    карта возможностей G474
    04-sdmmc-spi-glaz.md     SDMMC host против SPI slave Глаза
    examples/                partitions.csv, выбор хранилища, тесты
  13-esp-idf-praktika/       практика: поиск ESP-IDF/STM32, проекты
    README.md                индекс и ключевые слова поиска
    01-poisk-bez-google.md   examples/README/.h ESP-IDF 5.3.2
    02-requires.md           REQUIRES/PRIV_REQUIRES, особый main
    03-obrazec-adc.md        образец ADC ESP32-S3
    04-obrazec-spi-slave.md  SPI Slave, DMA-буфер и PSRAM
    05-obrazec-esp-now.md    NVS/netif/event/Wi-Fi/ESP-NOW/peer
    06-ustroystvo-proekta-esp-idf.md дерево, sdkconfig, partitions
    07-ustroystvo-proekta-stm32g474.md CubeMX/CMake, Core/Drivers
    08-sravnenie-proektov-esp-stm.md сравнение проектов
    09-poisk-stm32g474.md    CubeG4 Examples/HAL/LL/RM0440/CMSIS
    10-hal-ll-registry-adc.md HAL→LL→регистры ADC PA0
    examples/                ESP32-S3 проект и ADC G474 на регистрах
  14-logika-c/               логика C: структуры, ring, стек, время
    README.md                индекс и ключевые слова поиска
    01-struktury-massivy.md  конфиг/состояние, const/NULL/size_t
    02-koltsevoy-bufer.md    SPSC, atomic, ёмкость N, переполнение
    03-stek.md               LIFO через count, границы
    04-usloviya-cikly-vremya.md guard, гистерезис, debounce, таймауты
    05-state-machine-shablon-modulya.md enum, wire-format, .h/.c
    examples/                чистая логика и host-тесты
  15-priemy/                 сборник приёмов ТЗ-1…ТЗ-6 по симптому
    README.md                индекс, поиск по симптому, ключевые слова
    01-interpolyaciya-cena-deleniya.md наклон Δy/Δx, кусочная таблица
    02-fixed-point.md        сначала умножить, потом делить, Q4/Q8
    03-ema-oversampling.md   демпфер стрелки, пачка замеров, dither
    04-gisterezis-mertvaya-zona-fault.md пороги, split-range, авария
    05-srednee-maksimum-rampa.md два датчика, slew-rate
    06-pid-nastroyka.md      P/I/D, anti-windup, симптомы настройки
    07-state-machine-debounce.md состояния без ёлки, кнопки
    08-ukazateli-kasty-dma-fayly.md адреса, касты, .h/.c
    examples/                чистая логика приёмов и host-тесты
  16-bare-metal-g474/        без CubeIDE: RM0440, лист, регистры, сборка
    README.md                индекс и ключевые слова поиска
    01-dokumenty-i-pamyat.md datasheet/RM0440/errata/PM0214, память
    02-rcc-gpio-adc-tim.md   RCC, MODER/AF, ADC, TIM/PWM
    03-i2c-usart-nvic.md     TIMINGR, BRR, NVIC, EXTI/debounce
    04-startup-linker-sborka-proshivka.md startup, linker, OpenOCD
    05-istochniki-algoritmov.md ТАУ/PID/Smith/Kalman/feedforward
  17-jtag-otladka/           JTAG/SWD, загрузка и отладка всеми способами
    README.md                зонды, OpenOCD/GDB, SWO/ITM, ETM, DFU, RDP
    examples/                openocd-g474.cfg, gdb-сессия, swo_itm.c
  18-impulsnye-istocniki/    импульсные источники питания от выбора до отладки
    README.md                карта топологий, мощности, безопасность сети
    01..07-*.md              buck/boost/SEPIC, flyback/forward, мосты/LLC,
                             магнитика, защита/EMI, обратная связь/layout,
                             киловатты, чопперы, драйверы, IGBT/SiC/GaN
    examples/                smps_calc.py калькулятор с тестами
  19-operacionnye-usiliteli/ операционные усилители от картины до дыма
    README.md                два правила, таблица выбора схемы
    01..06-*.md              идеальный/реальный, базовые схемы,
                             дифференциальный и инструментальный подробно,
                             активные фильтры и антиалиасный, компаратор/
                             Шмитт/генераторы, питание/выбор/защита
    examples/                opamp_calc.py калькулятор с тестами
  20-rf-vch-praktika/        RF/ВЧ практика: модули, антенны, стол
    README.md                бюджет линка одной картиной, правила
    01..06-*.md              дБ/КСВ, антенны/PCB/кабели, бюджет линка
                             и модули, фильтры/экран/помехи, измерения
                             и «не добивает», S-параметры/Смит/книги
    examples/                rf_calc.py калькулятор с тестами
  21-shemotehnika-analogovyh-kaskadov/ аналоговые каскады на пальцах
    README.md                принцип переходов, правила практики
    01..06-*.md              картина/rэ/погрешность, точка и токи покоя,
                             выбор точки, ОЭ/ОБ/ОК, антенный ОБ, полевые
                             ОИ/ОЗ/ОС, типовые задачи с решением
    examples/                kaskad_calc.py калькулятор с тестами
  22-elektroprivod-praktika/ электропривод: расчёт от нагрузки
    README.md                правила практики, границы
    01..04-*.md              нагрузка/выбор мотора, каскад цифрами,
                             траектория/упругость, ДПТ/шаговик/V/f,
                             тепло I2t и тормозной резистор
    examples/                drive_calc.py калькулятор с тестами
  23-batareya-i-son/         батарея и сон: бюджет тока, зарядка, солнце
    README.md                правила практики, границы
    01..05-*.md              бюджет тока, режимы сна STM32/ESP32, выбор
                             батареи, CC/CV и защита, солнечная панель
    examples/                battery_calc.py калькулятор с тестами
  24-kicad-svoya-plata/      KiCad: своя плата от схемы до заказа
    README.md                правила практики, границы
    01..04-*.md              схема/футпринты, стек и правила, Gerber и
                             заказ, монтаж и первое включение
    examples/                kicad_calc.py калькулятор с тестами
  25-periferiya-vokrug-mk/   периферия вокруг МК: каталог и выбор
    README.md                пять вопросов выбора, правила, границы
    01..06-*.md              карта/шины/уровни, энкодеры/кнопки, датчики,
                             экраны, шаговики/сервы/реле, платы расширения
    examples/                periferiya_calc.py калькулятор с тестами
  26-baza-elektroniki/      база электроники с нуля: компоненты
    README.md                карта раздела, как пользоваться
    01..11-*.md              электричество, резисторы, конденсаторы,
                             дроссели/трансформаторы, диоды/Шоттки,
                             транзистор, MOSFET, IGBT/тиристор,
                             антенны, остальные компоненты, даташит
    examples/                elektronika_calc.py калькулятор с тестами
  27-python-pk-mk/          приложение на Python ПК-МК
  28-vokrug-koda/           Git/CI/тесты/лог/бюджет/сдача проекта
  29-ii-lokalnaya-model/    ИИ и локальная модель: RAG, SearXNG, need_*
  30-bazy-dannyh-api/       базы данных: скелет по ТЗ Вояк + API и код
  31-konteynery-api/        контейнеры: Docker/Podman, compose, API
  32-virtualizaciya/        виртуализация: KVM/QEMU, VirtualBox, VMware, LXC
  33-hranenie-faylovye-sistemy-zagruzchiki/
                             хранение и память: диски, ФС, RAID/LVM/LUKS,
                             GRUB/UEFI, бэкап Win/Linux, NAS, SSH, безопасность
  34-servernye-tehnologii/  серверы: nginx/Apache, прокси, TLS, systemd, логи
  35-sborka-sistemy-celikom/ сборка системы: контракты, версии, офлайн, парк
  36-polzovatelskiy-interfeys/ веб-UI, дашборды, PWA, LVGL, мобильный клиент
  37-video-rtsp-onvif-ffmpeg/ видео: RTSP/ONVIF, ffmpeg, движение, архив
  38-vstraivaemy-linux/     Debian/Buildroot/Yocto/OpenWrt, DT, A/B, watchdog
  39-bezopasnost-ustroystv-i-sistemy/ угрозы, mTLS, ключи, secure boot, отзыв
  40-nablyudaemost-i-ekspluataciya/ Prometheus/Grafana, алерты, Ansible, SLO
  41-promyshlennaya-avtomatika/ ПЛК/SCADA, CANopen, Modbus TCP, OPC UA, шкаф
  42-radio-i-svyaz-glubzhe/ USB, Ethernet МК, LTE/GNSS, Zigbee/Thread/Matter
  43-dsp-i-signaly/         FFT/CMSIS-DSP, биквады, Q15, I2S, DCMI
  44-teplo-mehanika-korpus/ радиаторы, корпус, кабель, IP, вибрация
  45-energetika-obekta/     солнце, инвертор, аккумулятор, генератор/АВР, ИБП
  46-metrologiya-i-kalibrovka/ погрешности, калибровка, эталоны, протокол
```

## Маршруты

Один учебник, разные входы. Выбирай маршрут под свою задачу, а не под
«правильный порядок»: электронщику с мотором не нужен путь новичка, а
новичку рано в FOC. Внутри маршрута порядок уже продуман.

**Электронщик с базовой Си.** `00-start/ALGORITM-G474.md` как метод, затем
`00-start/elektronshik/` по файлам: маршрут мотор+АВР, шпаргалка G474,
расчёты с тестами. Дальше модули по задаче, без дублирования алгоритма.

**Новичок.** `00-start` целиком по шагам со сквозным примером ТЗ-1, затем
`01-adc` уровень 1, `02-timers` уровень 1–2, `03-interrupts` уровни 1–2.
Практика — проект `06-projects/termokontroller-tz`, ТЗ по порядку.

**Рабочий уровень.** `00-start` как чек-лист метода, `01-adc` уровни 2–3
(таймер+DMA, скан, диагностика), `02-timers` уровень 2–3 (ШИМ, энкодер,
захват), `03-interrupts` уровни 2–4 (флаги, приоритеты, FreeRTOS).

**Профи.** `01-adc` уровни 4–5 (dual simultaneous, синхронный ток,
осциллограф), `04-motors-380v` целиком, `03-interrupts` уровень 5
(HardFault и посмертная диагностика), `05-scope`.

**Edge AI.** `07-edge-ai` после рабочего уровня: сначала алгоритм
обучения и разделение данных без утечки, затем интерфейс на фейковых
моделях (`examples/test_edge_ai.py`), потом свой детектор за тем же
контрактом. Опасность считает слой решения, а не модель по score.

**Следящий привод.** `08-tracking-drive` после `02-timers` и
`03-interrupts`: сначала G474 часть (TIM2 PWM, UART протокол seq+CRC,
slew-rate, watchdog), затем верхний уровень (Калман по пеленгу с
предсказанием на задержку, PID в градусах), тесты
`examples/test_tracking_drive.py` и сквозной пример с цифрами.

**Изображения без ИИ.** `09-image-tracking-no-ai` после
`08-tracking-drive`: сначала HSV/OpenCV на верхнем уровне, затем тот же
алгоритм на G474 (компоненты, ворота, гистерезис), захват камеры без
DCMI и калибровка порогов. Центр пятна отсюда идёт в Калман/PID
модуля 08.

**Bootloader и OTA.** `10-bootloader-ota` после `00-start` и
`03-interrupts`: сначала карта Flash и DBANK, затем чистая логика
bootinfo и её тесты, прыжок bootloader, приём образа кусками по UART,
специально сломанный pending с откатом и OTA по воздуху через
ESP32-S3 шлюз (подпись проверяет G474). Основная часть — G474 Nucleo.

**Память.** `11-pamyat` отдельным уроком после `00-start`: цель и
маршрут чтения в README модуля, затем основы стека/кучи, ESP32-S3 и
PSRAM, STM32 и линкер, автомобильные ЭБУ, указатели/структуры,
шины и адресное пространство G474, примеры с тестами, контрольные
вопросы и задания. Читать до больших буферов, DMA и OTA.

**Хранение и карты.** `12-hranenie-i-karty` после модуля 11: сначала
NVS и выбор хранилища, затем карта своего чипа, SDMMC/SPI — когда
появляется карта или фотоловушка.

**Практика поиска.** `13-esp-idf-praktika` после модуля 12: сначала
поиск ESP-IDF и REQUIRES, затем образцы ADC/SPI/ESP-NOW, устройство
проектов ESP-IDF и STM32G474, поиск CubeG4/RM0440 и переход
HAL→LL→регистры.

**Логика на C.** `14-logika-c` после модуля 11 или параллельно с
практикой: структуры и массивы, SPSC ring, стек, условия и время,
state machine и шаблон модуля с host-тестами.

**Приёмы.** `15-priemy` — справочник по симптому из ТЗ-1…ТЗ-6:
интерполяция, fixed-point, EMA/oversampling, гистерезис и FAULT,
среднее/максимум, рампа, PID, state machine, debounce, указатели/DMA.
Подробности остаются в уроках ТЗ, здесь механизм и границы.

**Bare-metal без CubeIDE.** `16-bare-metal-g474` после `00-start` и
модуля 13: документы и память, лист регистров RCC/GPIO/ADC/TIM,
I2C/USART/NVIC, startup/linker/CMSIS, сборка arm-none-eabi, прошивка
OpenOCD/ST-Link и библиография алгоритмов.

## Модули и код

Шпаргалка: модуль, что внутри, где код. Подробности — в самих модулях,
здесь только чтобы быстро найти нужную папку.

| Модуль | Что внутри | Код |
|---|---|---|
| 00-start | Метод разработки, словарь, сквозной пример, чек-листы; маршрут электронщика мотор+АВР, шпаргалка и расчёты отдельными файлами | `00-start/elektronshik/examples/` |
| 01-adc | Опора, калибровка, sampling, DMA, dual, scope | `01-adc/examples/` |
| 02-timers | PSC/ARR, TRGO, ШИМ, энкодер, захват, моторы НН | `02-timers/examples/` |
| 03-interrupts | EXTI, флаги, ORE, NVIC, FreeRTOS, HardFault | `03-interrupts/examples/` |
| 04-motors-380v | VFD против своего инвертора, шина, ключи, HRTIM, защиты; подраздел foc-avto: fail-safe, FOC-математика, автоидентификация мотора с разборки | `04-motors-380v/examples/`, `04-motors-380v/foc-avto/examples/` |
| 05-scope | Границы учебного осциллографа на ADC | в `01-adc` уровень 5 |
| 06-projects | ТЗ-1…ТЗ-10 отдельным тренировочным проектом | по ТЗ |
| 07-edge-ai | Данные без утечки, метрики, калибровка, квантование, контракт наблюдений, безопасный отказ | `07-edge-ai/examples/` |
| 08-tracking-drive | Серво PWM на регистрах, UART seq+CRC, watchdog/fail-safe, Калман по пеленгу, PID в градусах | `08-tracking-drive/examples/` |
| 09-image-tracking-no-ai | Трекинг пятна без ИИ: HSV-маска, компоненты, ворота, гистерезис; C на G474, камера OV7670+FIFO без DCMI | `09-image-tracking-no-ai/examples/` |
| 10-bootloader-ota | Bootloader/OTA A/B: DBANK и карта Flash, две копии bootinfo, pending/mark-valid, откат, приём по UART, OTA по воздуху ESP32-S3 шлюзом, антиоткат и подпись | `10-bootloader-ota/examples/` |
| 11-pamyat | Память отдельно: стек/куча/статика, malloc/new/delete, утечки и фрагментация, ESP32-S3 SRAM/кэш/PSRAM и heap_caps, STM32 секции/CCM/линкер, автомобильные ЭБУ MISRA/AUTOSAR, указатели/структуры/padding/список, статическое кольцо PSRAM, I/D/S-bus, BusMatrix и AHB/APB G474 | `11-pamyat/examples/` |
| 12-hranenie-i-karty | Хранение и карты возможностей: три лица NVS и выбор хранилища, карта ESP32-S3 по ESP-IDF 5.x, карта STM32G474, SDMMC host против SPI slave для Глаза фотоловушки | `12-hranenie-i-karty/examples/` |
| 13-esp-idf-praktika | Практика поиска и проектов: ESP-IDF examples/README/.h, REQUIRES/PRIV_REQUIRES, ADC/SPI Slave/ESP-NOW образцы, устройство проектов ESP-IDF и STM32G474, сравнение, CubeG4/HAL/LL/RM0440/CMSIS, HAL→LL→регистры ADC PA0 | `13-esp-idf-praktika/examples/` |
| 14-logika-c | Логика на C: конфиг/состояние и enum, массивы с size_t count, SPSC ring на atomic с ёмкостью N, стек LIFO, guard clause, гистерезис, debounce, время с переполнением, state machine, wire-format пакета и шаблон модуля | `14-logika-c/examples/` |
| 15-priemy | Сборник приёмов ТЗ-1…ТЗ-6 по симптому: интерполяция/цена деления, fixed-point, EMA/oversampling, гистерезис/мёртвая зона/FAULT, среднее против максимума, рампа, PID и настройка, state machine, debounce, указатели/касты/DMA, разбивка по файлам | `15-priemy/examples/` |
| 16-bare-metal-g474 | Bare-metal без CubeIDE: datasheet/RM0440/errata/PM0214, карта памяти и CCM, лист регистров, RCC/GPIO MODER/AF/ADC/TIM, I2C TIMINGR/USART BRR/NVIC, startup/linker/CMSIS, сборка arm-none-eabi, прошивка OpenOCD/ST-Link, источники ТАУ/PID/Smith/Kalman/feedforward | — |
| 17-jtag-otladka | JTAG/SWD, OpenOCD/GDB, SWO/ITM, DFU, RDP, восстановление | `17-jtag-otladka/examples/` |
| 18-impulsnye-istocniki | ИИП: топологии, обмотки, сердечники, снабберы, EMI, драйверы, IGBT/SiC/GaN, desat, первый пуск | `18-impulsnye-istocniki/examples/` |
| 19-operacionnye-usiliteli | ОУ: идеальный/реальный, базовые схемы, дифференциальный и инструментальный (CMRR, шунт, INA), активные фильтры Саллен-Ки/MFB, антиалиасный, компаратор/Шмитт, генераторы, выбор и защита | `19-operacionnye-usiliteli/examples/` |
| 20-rf-vch-praktika | RF/ВЧ: дБ/дБм/EIRP, КСВ и согласование, антенны/keepout/50 Ом PCB, кабели, бюджет линка/Френель, выбор LoRa/Wi-Fi/BLE/ESP-NOW, фильтры/экран/десенситизация, NanoVNA/анализатор, «не добивает» по шагам, S-параметры/Смит справкой | `20-rf-vch-praktika/examples/` |
| 21-shemotehnika-analogovyh-kaskadov | Схемотехника аналоговых устройств: принцип переходов, токи покоя/напряжения, выбор рабочей точки, ОЭ/ОБ/ОК, антенный усилитель ОБ, полевые ОИ/ОЗ/ОС, типовые задачи, погрешность практики | `21-shemotehnika-analogovyh-kaskadov/examples/` |
| 22-elektroprivod-praktika | Электропривод для практики: нагрузка/инерция/приведение, выбор мотора по пику/RMS/скорости, каскад ток/скорость/позиция от J и Kt, ошибка следования, трапеция/S-кривая, feedforward, резонанс/notch/люфт, ДПТ/шаговик/асинхронный V/f, I²t, тормозной резистор | `22-elektroprivod-praktika/examples/` |
| 23-batareya-i-son | Батарея и сон: бюджет тока и заряд за цикл, утечки и quiescent, режимы сна STM32/ESP32 и цена радио, выбор батареи и холод, зарядка CC/CV/TP4056 и защита, измерение заряда, солнечная панель, пример «Кирпича» | `23-batareya-i-son/examples/` |
| 24-kicad-svoya-plata | KiCad своя плата: схема/ERC/футпринты по даташиту, стек 2/4 слоя и правила фабрики, Gerber/drill/BOM/CPL и заказ, монтаж, первое включение от ЛБП с ограничением тока | `24-kicad-svoya-plata/examples/` |
| 25-periferiya-vokrug-mk | Периферия вокруг МК: каталог по семействам, интерфейсы/уровни/адреса I2C/подтяжки, энкодеры EC11/AS5600, датчики по величинам, экраны OLED/LCD/TFT, шаговики/сервы/реле, платы расширения, ловушки модулей | `25-periferiya-vokrug-mk/examples/` |
| 26-baza-elektroniki | База электроники с нуля: ток/напряжение/Ом/RMS, резисторы, конденсаторы, дроссели/трансформаторы, диоды/Шоттки/стабилитрон/TVS, транзистор-ключ, MOSFET, IGBT/тиристор/симистор, антенны, реле/кварц/предохранители/тепло, схема/даташит/проверка; глубина по ссылкам в модули 18-25 | `26-baza-elektroniki/examples/` |
| 27-python-pk-mk | Приложение на Python ПК–МК: архитектура транспорт/протокол/интерфейс, обзор протоколов (Modbus, свой кадр CRC, текстовый, CAN, USB CDC, WebSocket, REST, CoAP, OPC UA), RS485 pyserial, Ethernet TCP/UDP, терминал и окно tkinter потоки+очередь, сторона МК, симулятор | `27-python-pk-mk/examples/` |
| 28-vokrug-koda | Что вокруг кода: Git-цикл с откатом/ветками/конфликтами, CI локальный и GitHub Actions, хост-тесты с моками и HIL, лог-чёрный ящик с ротацией, экономика и бюджет цифрами, сдача README/DEMO/check, шаблоны | `28-vokrug-koda/examples/` |
| 29-ii-lokalnaya-model | Работа с ИИ и локальной моделью: параметры генерации и бюджет контекста, задание картой и файлами кусками, RAG на SQLite FTS5, SearXNG в Docker, агент база+поиск+модель, протокол need_info/choice/manual, проверка ответов скриптом | `29-ii-lokalnaya-model/examples/` |
| 30-bazy-dannyh-api | Базы данных: полный скелет по ТЗ Вояк (модель, нормализация, индексы, транзакции, SQLite/PostgreSQL на Debian, NoSQL, диагностика, практика) и API с копипастом (DB-API, параметры против инъекций, SQLite PRAGMA/executemany/бэкап, psycopg пул/RETURNING/COPY/savepoint, повторы 40001/40P01, ORM честно, миграции, тесты) | `30-bazy-dannyh-api/examples/` |
| 31-konteynery-api | Контейнеры и API: namespaces/cgroups, Docker против Podman и rootless, Dockerfile и multi-stage, сети/тома/устройства /dev, compose с healthcheck, Engine API REST и Python docker SDK, Debian daemon.json/quadlet, диагностика по симптомам, бэкап томов | `31-konteynery-api/examples/` |
| 32-virtualizaciya | Виртуализация: гипервизоры и выбор VM/LXC/контейнер, KVM/QEMU и virsh/virt-install копипастом, VirtualBox/VBoxManage, VMware/vmrun/ESXi, LXC/Incus, сеть NAT/мост/macvlan, проброс USB/PCI/GPU VFIO, снимки против бэкапа, Debian файлы и диагностика | `32-virtualizaciya/examples/` |
| 33-hranenie-faylovye-sistemy-zagruzchiki | Хранение, память и загрузчики: диски/разделы/GPT/SMART, ext4/btrfs/xfs/FAT и fstab по UUID, RAID/LVM/LUKS стеком, UEFI/GRUB/systemd-boot и восстановление через chroot, RAM/кэш/swap и технологии NAND/HDD, копирование и бэкап rsync/restic/robocopy в Linux и Windows, NAS/облака/rclone, SSH Debian с туннелями, безопасность и копии вне сети | `33-hranenie-faylovye-sistemy-zagruzchiki/examples/` |
| 34-servernye-tehnologii | Серверные технологии: цепочка DNS→порт→прокси→приложение, nginx и Apache на Debian, обратный прокси и заголовки, WebSocket, TLS и Let's Encrypt, systemd-сервис и таймеры, journald и access.log, мониторинг health, развёртывание с откатом и диагностика по симптомам | `34-servernye-tehnologii/examples/` |

| 35-sborka-sistemy-celikom | Сборка системы целиком: архитектура и контракты между узлами, версии протокола/прошивки/конфига/схемы, provisioning, время события/приёма/монотонное, офлайн-очереди и идемпотентность, обновление парка волнами, деградация при потере связи/сервера | `35-sborka-sistemy-celikom/examples/` |
| 36-polzovatelskiy-interfeys | Пользовательский интерфейс: веб-UI без фреймворка и фреймворки честно, дашборды с возрастом данных, PWA и ловушка кэша, LVGL и меню автоматом, мобильный клиент, доступность и полевые условия | `36-polzovatelskiy-interfeys/examples/` |
| 37-video-rtsp-onvif-ffmpeg | Видео: RTSP/ONVIF и отдельная сеть камер, H.264/H.265/MJPEG и битрейт, ffmpeg/ffprobe копипастом, запись по движению с пред/пост-буфером, расчёт архива и ротация, детект без ИИ и с ИИ, ночь/ИК/PoE, диагностика | `37-video-rtsp-onvif-ffmpeg/examples/` |
| 38-vstraivaemy-linux | Встраиваемый Linux: Debian на мини-ПК/Pi против Buildroot/Yocto/OpenWrt по цене входа, свой образ, device tree, GPIO/I2C/SPI/UART из Linux, read-only корень и overlay, watchdog, обновление A/B и восстановление, real-time честно | `38-vstraivaemy-linux/examples/` |
| 39-bezopasnost-ustroystv-i-sistemy | Безопасность устройств и системы: модель угроз, пользователи/роли/OAuth/JWT честно, сертификаты и mTLS, provisioning ключей, secure boot и подпись прошивки, секреты и secure element, отзыв устройства, физическая защита, CRA обзорно | `39-bezopasnost-ustroystv-i-sistemy/examples/` |
| 40-nablyudaemost-i-ekspluataciya | Наблюдаемость и эксплуатация: метрики/логи/трейсы, Prometheus/Grafana, алертинг с гистерезисом, очереди MQTT/Redis, Ansible и healthchecks, SLO, эксплуатация парка, runbook | `40-nablyudaemost-i-ekspluataciya/examples/` |
| 41-promyshlennaya-avtomatika | Промышленная автоматика: ПЛК/SCADA/HMI, CANopen, Modbus TCP, OPC UA, EtherCAT/PROFINET обзорно, поле 4–20 мА/0–10 В/24 В, шкаф, безопасность машин, ретрофит с FAT/SAT и откатом | `41-promyshlennaya-avtomatika/examples/` |
| 42-radio-i-svyaz-glubzhe | Радио и связь глубже: USB-устройство CDC/HID/MSC/DFU, Ethernet W5500 против MAC+PHY, LTE Cat-M1/NB-IoT и GNSS, Zigbee/Thread/Matter/LoRaWAN, таблица выбора канала по дальности, потреблению и цене владения | `42-radio-i-svyaz-glubzhe/examples/` |
| 43-dsp-i-signaly | DSP и сигналы: FFT и окна, утечка и алиасинг, CMSIS-DSP, FIR/IIR и биквады RBJ, Q15/Q31 и нагрузка в тактах, аудио I2S/SAI, камера DCMI честно, практикум измерений и Гёрцель | `43-dsp-i-signaly/examples/` |
| 44-teplo-mehanika-korpus | Тепло, механика и корпус: тепловая цепь и радиатор цифрами, вентиляция и точка росы, кабель и разъёмы, IP и герметичность, вибрация/крепёж/материалы, сквозной расчёт и протокол замера | `44-teplo-mehanika-korpus/examples/` |
| 45-energetika-obekta | Энергетика объекта: баланс энергии и критические нагрузки, солнце и инвертор, аккумулятор и ИБП, генератор и АВР, защита и заземление обзорно, честная окупаемость и схемы словами | `45-energetika-obekta/examples/` |
| 46-metrologiya-i-kalibrovka | Метрология и калибровка: измерительная цепь и бюджет погрешностей, калибровка по точкам и МНК, подручные эталоны и прослеживаемость, неопределённость k=2, протокол as-found/as-left и честная подпись | `46-metrologiya-i-kalibrovka/examples/` |

Примеры — образцы фрагментов, не готовые прошивки: пины, AF, схема платы и
безопасные состояния задаются проектом. Синтаксис проверен с заглушками LL,
имена сверены с заголовками STM32G4. Аппаратных тестов не было.

Безопасность силовой части — по квалификации и расчёту, см. `04-motors-380v`:
для большинства задач готовый частотный преобразователь, свой инвертор на
сеть — не учебный проект.
