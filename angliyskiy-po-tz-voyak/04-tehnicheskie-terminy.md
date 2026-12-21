# Уровень 4. Технические термины: радиоэлектроника, IT, микроконтроллеры

## Короткий ответ

Технический английский легче бытового: термины однозначны, предложения в даташитах короткие, половина слов знакома по русским заимствованиям. Трудность не в терминах, а в глаголах вокруг них (connect, measure, replace, check) и в ложных друзьях — словах, похожих на русские, но означающих другое. Учить термины надо во фразах из даташитов и логов, а не списком: термин без глагола не работает.

## 1. Электроника и радио: ядро

| English | Русский | Фраза-пример |
|---|---|---|
| voltage | напряжение | Measure the voltage at the pin. |
| current | ток | The current is too high. |
| resistance / resistor | сопротивление / резистор | Check the resistor value. |
| capacitance / capacitor | ёмкость / конденсатор | The capacitor is dead. |
| inductance / inductor, coil | индуктивность / дроссель, катушка | |
| power supply | блок питания | The power supply is faulty. |
| ground (GND), earth | земля, масса | Connect it to ground. |
| wire, cable, connector | провод, кабель, разъём | The connector is loose. |
| pin, terminal | вывод, клемма | Pin 5 is not connected. |
| board, PCB | плата | The board is damaged. |
| circuit | цепь, схема | short circuit — короткое замыкание |
| fuse | предохранитель | The fuse is blown. — предохранитель сгорел |
| relay | реле | The relay doesn't click. |
| switch | выключатель, переключатель | |
| transistor, MOSFET, diode, LED | транзистор, мосфет, диод, светодиод | |
| amplifier | усилитель | gain — усиление |
| frequency | частота | bandwidth — полоса пропускания |
| signal, noise, interference | сигнал, шум, помеха | noise level — уровень шума |
| antenna | антенна | antenna gain — усиление антенны |
| transmitter / receiver | передатчик / приёмник | transceiver — трансивер |
| range | дальность, диапазон | operating range — рабочий диапазон |
| sensor | датчик | temperature sensor |
| load | нагрузка | under load — под нагрузкой |
| input / output | вход / выход | |
| threshold | порог | threshold voltage — пороговое напряжение |
| ripple | пульсации | ripple voltage |
| overheating | перегрев | The chip is overheating. |
| faulty, defective | неисправный | |
| soldering, to solder | пайка, паять | solder joint — паяное соединение |
| multimeter, oscilloscope | мультиметр, осциллограф | waveform — форма сигнала, осциллограмма |
| datasheet | техническое описание, даташит | See the datasheet, page 12. |
| rating, rated | номинал, номинальный | rated voltage — номинальное напряжение |
| tolerance | допуск | 5% tolerance |
| efficiency | КПД | |
| consumption | потребление | power consumption |
| battery, charger, charging | батарея, зарядное, зарядка | battery is low/dead — села/мертва |
| AC / DC | переменный / постоянный ток | AC voltage, DC supply |

Глаголы техника: connect/disconnect (подключить/отключить), measure (измерить), check (проверить), replace (заменить), repair/fix (починить), adjust (настроить, подрегулировать), tune (настроить частоту/контур), test (испытать), fail (отказать, выйти из строя), burn out (сгореть), overheat, short (замкнуть), break down (сломаться — о технике).

Фразы диагностики целиком:
- There is no voltage at the output. — на выходе нет напряжения.
- The voltage drops under load. — напряжение проседает под нагрузкой.
- It works on the bench, but not in the truck. — на столе работает, в машине нет.
- The problem is intermittent. — неисправность плавающая (то есть, то нет). Важное слово, в русском аналога одним словом нет.
- First check the fuses, then the ground connection.
- I need to measure the current consumption in sleep mode.

## 2. Микроконтроллеры и встроенные системы

| English | Русский |
|---|---|
| microcontroller (MCU) | микроконтроллер |
| firmware | прошивка |
| to flash | прошивать |
| bootloader | загрузчик |
| register | регистр |
| interrupt | прерывание |
| timer, counter | таймер, счётчик |
| clock, clock frequency | тактовый генератор/частота |
| peripheral | периферия |
| ADC / DAC | АЦП / ЦАП |
| PWM | ШИМ |
| GPIO | вывод общего назначения |
| pinout | распиновка |
| interface: UART, SPI, I2C, CAN bus | интерфейсы, шина CAN |
| baud rate | скорость передачи (бод) |
| buffer, stack, heap | буфер, стек, куча |
| overflow | переполнение |
| watchdog | сторожевой таймер |
| sleep mode, deep sleep | режим сна, глубокий сон |
| wake up | пробуждение |
| reset | сброс |
| debug, debugger | отладка, отладчик |
| breakpoint | точка останова |
| datasheet, reference manual | даташит, справочное руководство |
| errata | список известных ошибок чипа |
| sample rate | частота дискретизации |
| resolution | разрешение (АЦП, дисплея) |
| pull-up / pull-down resistor | подтягивающий резистор вверх/вниз |
| floating pin | висящий в воздухе вывод |
| noise immunity | помехоустойчивость |
| supply voltage range | диапазон напряжения питания |
| absolute maximum ratings | предельно допустимые параметры (превышение = смерть чипа) |
| typical / min / max values | типовые / мин / макс значения |
| application note | апнота, рекомендации по применению |
| evaluation board, dev board | отладочная плата |
| header, jumper | штырьковый разъём, перемычка |
| level shifter | преобразователь уровней |

Читать даташит по-английски — навык отдельный и быстрый: таблицы и заголовки понятны раньше текста. Порядок чтения: absolute maximum ratings → pinout → electrical characteristics → timing. Фразы-маркеры: must not exceed (не должно превышать), is not recommended (не рекомендуется), refer to (см. раздел), as shown in figure (как показано на рисунке), note that (обратите внимание).

## 3. IT и программы

| English | Русский |
|---|---|
| software / hardware | программы / железо |
| to install, to update, to upgrade | установить, обновить |
| settings, configuration | настройки, конфигурация |
| file, folder, directory | файл, папка, каталог |
| to download / upload | скачать / загрузить |
| network, connection | сеть, соединение |
| wireless, wired | беспроводной, проводной |
| password, account, user | пароль, учётная запись, пользователь |
| error, warning, failure | ошибка, предупреждение, отказ |
| to restart, to reboot | перезапустить, перезагрузить |
| backup | резервная копия |
| driver | драйвер (и водитель — по контексту) |
| operating system | операционная система |
| command line, terminal | командная строка, терминал |
| to compile, compiler | компилировать, компилятор |
| source code | исходный код |
| library | библиотека (программная) |
| bug | ошибка в программе |
| log | журнал, лог |
| default | по умолчанию |
| available / unavailable | доступно / недоступно |
| to enable / disable | включить / выключить (функцию) |
| to support | поддерживать (функцию, формат) |
| version, release | версия, выпуск |
| free of charge / free software | бесплатно / свободное ПО (free — оба смысла) |

Ошибки программ читаются по шаблону: что не удалось + почему. Failed to connect — не удалось подключиться. Permission denied — доступ запрещён. File not found. Out of memory — кончилась память. Timeout — истекло время ожидания. Глагол failed и существительное error/warning закрывают половину всех сообщений.

## 4. Автоэлектрика — рабочий минимум

engine (двигатель), starter (стартер), alternator (генератор), battery, fuse box (блок предохранителей), wiring (проводка), harness (жгут), connector, sensor, ECU (блок управления), fault code (код неисправности), diagnostics, ignition (зажигание), fuel pump (бензонасос), injector (форсунка), spark plug (свеча зажигания), ground connection (масса), voltage drop (падение напряжения), parasitic drain (утечка тока на стоянке), charging system (система зарядки).

- The alternator is not charging. — генератор не заряжает.
- There is a parasitic drain of 200 milliamps. — утечка 200 мА.
- The fault code says: low voltage. — код неисправности: низкое напряжение.

## 5. Ложные друзья — слова-ловушки

| English | На самом деле | А русское похожее будет |
|---|---|---|
| actual / actually | фактический / на самом деле | актуальный — relevant, topical |
| accurate | точный | аккуратный — tidy, careful |
| magazine | журнал | магазин — shop, store |
| fabric | ткань | фабрика — factory |
| data | данные | дата — date |
| control | управлять, контроль | (в технике чаще «управление») |
| instrument | прибор | инструмент — tool |
| conductor | проводник (ток) | кондуктор — ticket inspector |
| insulation | изоляция | |
| complex | сложный; комплекс | |
| intelligent | умный (о системе — «интеллектуальный») | интеллигентный — cultured |
| sympathetic | сочувствующий | симпатичный — nice, good-looking |
| chef | повар | шеф — boss |
| list | список | лист — sheet, leaf |
| camera | фото/видеокамера | камера (тюремная) — cell; камера шины — inner tube |
| motor | электродвигатель, мотор | двигатель вообще — engine (ДВС) |
| current | ток; текущий | |
| charge | заряд; заряжать; плата | |
| cell | элемент батареи; ячейка; сота | |
| terminal | клемма; терминал | |
| ground | земля, масса; грунт | |

## Практика уровня 4 (проверяемая)

1. Взять один даташит знакомого чипа: прочитать absolute maximum ratings и pinout без словаря, выписать 10 незнакомых слов во фразах.
2. Объяснить вслух по-английски одну свою схему или поломку: 1 минута, термины из таблиц + рамки уровня 2.
3. Прочитать лог ошибок/сообщения программы и пересказать, что случилось, своими словами.
4. Критерий: незнакомый технический текст понятен по смыслу без словаря, словарь нужен на отдельные слова, а не на каждое.

## Ошибки

- Учить термины списком без глаголов: знаешь слово voltage, не можешь сказать «напряжение проседает под нагрузкой». Термин + глагол + фраза.
- Переводить даташит дословно целиком. Даташит читается таблицами и выборочно, как справочник, а не как роман.
- Бояться произносить термины: voltage, current, firmware произносятся как слышатся в видео по технике; слушай своих по теме — произношение придёт с материалом уровня 3.

## Итог

Термины однозначны и учатся во фразах из даташитов; глаголы диагностики и ложные друзья — вот где настоящая работа уровня.
