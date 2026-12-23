# Китайские электромобили и гибриды: индекс и навигация

> Точка входа по китайским EV/PHEV/EREV в avto-diagnost. Отсюда — куда идти по симптому, по марке и по вопросу. Поиск в терминале и PWA: вводи марку, модель или симптом словами — «BYD Atto», «Zeekr 001», «GB/T не заряжается», «нет READY Voyah», «переходник CCS», «Blade разбежка», «Li Auto 12 В». Ключевые слова для поиска собраны внизу файла.

## Когда применять

- Приехала китайская электричка или гибрид, непонятно с чего начать.
- Надо быстро найти: какая батарея/порт/архитектура у модели, почему не заряжается, где типовые неисправности марки, какой софт нужен.
- Покупка/приёмка серой машины из Китая: рынок, аккаунт, SIM, запчасти.

## Карта раздела: четыре файла

| Файл | Что внутри | Когда открывать |
|---|---|---|
| `kitayskie-ev-indeks.md` (этот) | Навигация по симптому и марке, ключевые слова | Первым, если не знаешь куда |
| `kitayskie-ev-marki-modeli.md` | Марки/модели РБ/Польша/СНГ, батареи, 400/800 В, порты по рынку, идентификация, запчасти, софт по маркам | «Что это за машина и что у неё внутри» |
| `kitayskie-ev-zaryadka-gbt-ccs.md` | GB/T AC/DC пины и сигналы, CCS2/Type 2, переходники, V2L, станции РБ/Польша, ошибки зарядки по этапам | «Не заряжается / медленно / переходник» |
| `kitayskie-ev-diagnostika-remont.md` | Архитектура, BMS, 12 В, изоляция, инвертор, DTC, планы по жалобам, типовые неисправности по маркам, доноры, HV-границы | «Не едет / нет READY / ошибка / ремонт» |

Общие методики, на которые раздел опирается и не дублирует: `hv-bezopasnost.md` (всегда первой при HV), `ev-zaryadka.md`, `ev-12v-i-gotovnost.md`, `batarei-yacheyki.md`, `hv-bloki-bms-razborka.md`, `invertor-motor.md`, `izolyaciya-hv.md`, `gibrid-vidy.md`, `rodnoy-soft-pribory.md`, `klyuchi-dobavlenie.md`, `proverka-pered-pokupkoy.md`, `can-shina.md`, `utechka-toka.md`.

## Навигация по симптому

| Симптом / жалоба | Сначала | Потом |
|---|---|---|
| Не заряжается AC дома | `kitayskie-ev-zaryadka-gbt-ccs.md` диагностика AC | `ev-zaryadka.md`, `ev-12v-i-gotovnost.md` |
| Не заряжается DC, AC работает | `kitayskie-ev-zaryadka-gbt-ccs.md` этапы GB/T 27930 / переходник | `izolyaciya-hv.md` |
| Заряжается медленно | `kitayskie-ev-zaryadka-gbt-ccs.md` кривые, холод, OBC | `batarei-yacheyki.md` разбежка |
| Кабель не отпускает / не блокируется | `kitayskie-ev-zaryadka-gbt-ccs.md` блокиратор | мануал: аварийное отпускание |
| Нет READY, не едет | `kitayskie-ev-diagnostika-remont.md` план «нет READY» | `ev-12v-i-gotovnost.md`, `hv-bezopasnost.md` |
| Ограничение мощности, «черепаха» | `kitayskie-ev-diagnostika-remont.md` ограничение | `batarei-yacheyki.md`, охлаждение |
| Разряжается 12 В за ночь | `kitayskie-ev-diagnostika-remont.md` 12 В и сон | `utechka-toka.md`, `zaryadka-12v.md` |
| Ошибка изоляции, HV-отключение | `izolyaciya-hv.md` | `kitayskie-ev-diagnostika-remont.md` изоляция по веткам |
| Запас хода упал, SOH под вопросом | `batarei-yacheyki.md` | `kitayskie-ev-diagnostika-remont.md` SOH и LFP |
| Шум, вибрация, редуктор | `kitayskie-ev-diagnostika-remont.md` шум | `invertor-motor.md` |
| Перегрев, климат не холодит/не греет | `kitayskie-ev-diagnostika-remont.md` тепловой контур | `ohlazhdenie-ventilyator.md` |
| Ошибки DTC непонятные, китайские коды | `kitayskie-ev-diagnostika-remont.md` DTC | `rodnoy-soft-pribory.md`, `oshibki-obd.md` |
| Ключ, телефон-ключ, аккаунт, SIM, карты | `kitayskie-ev-marki-modeli.md` рынок и аккаунт | `klyuchi-dobavlenie.md` |
| Покупка серой машины из Китая | `kitayskie-ev-marki-modeli.md` идентификация и приёмка | `proverka-pered-pokupkoy.md` |
| Запчасть: где брать, донор, привязка | `kitayskie-ev-marki-modeli.md` запчасти; `kitayskie-ev-diagnostika-remont.md` доноры | `hv-bloki-bms-razborka.md`, `ebu-s-razborki.md` |
| После ДТП / затопления / запах батареи | `hv-bezopasnost.md` | `kitayskie-ev-diagnostika-remont.md` карантин |

## Навигация по марке

| Марка | Модели-ориентиры | Где смотреть |
|---|---|---|
| BYD | Seagull, Dolphin, Atto 3/Yuan Plus, Seal, Han, Tang, Song/Qin DM-i | марки-модели: BYD, Blade LFP; зарядка: V2L, GB/T; диагностика: типовые BYD |
| Geely / Belgee | Geometry C/E, EX5/Galaxy E5, Emgrand EV | марки-модели: Geely; диагностика: типовые Geely/Zeekr |
| Zeekr / Lynk & Co | 001, 007, X, 7X; Lynk 01/08 PHEV | марки-модели: Zeekr 800 В; диагностика: пневма, типовые |
| Voyah | Free, Dream, Passion | марки-модели: Voyah; диагностика: пневма, типовые Voyah |
| Li Auto | One, L6–L9, Mega | марки-модели: EREV; диагностика: типовые Li Auto |
| Aito / Huawei | M5, M7, M9, Luxeed, Stelato | марки-модели: Aito; аккаунт и софт |
| Changan / Deepal / Avatr | SL03, S07, Avatr 11/12 | марки-модели: Changan; диагностика: типовые Deepal |
| Chery / Omoda / Jaecoo / Exeed | Tiggo PHEV, Omoda E5, Jaecoo J7 PHEV | марки-модели: Chery; диагностика: PHEV типовые |
| Haval / GWM / Ora / Wey / Tank | Jolion/H6 HEV, Ora 03, Tank Hi4-T | марки-модели: GWM; диагностика: типовые Ora |
| MG / SAIC | MG4, MG5, ZS EV, Marvel R, HS PHEV | марки-модели: MG европейский CCS2; диагностика: типовые MG |
| Dongfeng / Forthing / Nammi | Box, Forthing PHEV, Voyah отдельно | марки-модели: Dongfeng |
| Hongqi / FAW | E-QM5, E-HS9 | марки-модели: Hongqi |
| GAC Aion / Hyptec | Aion Y/S, Hyptec | марки-модели: Aion |
| NIO / XPeng / Leapmotor / Neta | ET5/ES6, G6/G9/P7, T03/C10, Neta V/U | марки-модели: NIO BaaS, XPeng, Leapmotor |
| Wuling / Baojun / JAC / Skywell / Weltmeister | Hongguang Mini EV и др. | марки-модели: бюджет и риск марки |
| Tesla Shanghai | Model 3/Y китайской сборки | марки-модели: коротко, софт Toolbox |

## Чек-лист

1. **Идентификация.** Проверка: марка, модель, год, VIN, рынок по порту и языку. Норма: рынок определён до диагностики. Если не норма -> `kitayskie-ev-marki-modeli.md` таблица идентификации.
2. **Безопасность.** Проверка: HV-работы предстоят или только 12 В/сканер. Норма: при HV — `hv-bezopasnost.md` первой. Если не норма (нет СИЗ/мануала) -> только 12 В и сканер.
3. **Симптом одной фразой.** Проверка: жалоба записана словами клиента и воспроизведена. Норма: понятно, зарядка, READY, мощность, 12 В или комфорт. Если не норма -> не чинить по пересказу.
4. **Выбор файла по таблице симптома.** Проверка: открыт нужный из трёх файлов раздела. Норма: план по шагам оттуда. Если не норма -> вернуться к карте раздела выше.
5. **12 В и полный скан до HV.** Проверка: напряжение 12 В, ошибки всех блоков сохранены. Норма: 12 В в норме, скан в протоколе. Если не норма -> `ev-12v-i-gotovnost.md` сначала.
6. **Нормы только по мануалу.** Проверка: каждая цифра-порог сверена с VIN/рынком/SW. Норма: ориентиры раздела не выдаются за норму. Если не норма -> вывод предварительный, записать честно.

## Типовые неисправности

- Самая частая «поломка» китайской электрички в СНГ — не железо, а рынок: GB/T вместо CCS2, аккаунт +86, SIM, карты, OTA, язык, отсутствие дилерского софта. Сначала идентификация, потом ремонт.
- Вторая по частоте — 12 В: мёртвая 12 В выглядит как смерть всей машины. Третья — зарядка через переходник и холодная LFP.
- Типовые неисправности по маркам и системам — в `kitayskie-ev-diagnostika-remont.md`, здесь не дублируются.

## Подтверждение перед заменой

- Перед заменой любого HV-блока: идентификация рынка и SW, полный скан сохранён, питание/массы/HVIL проверены, привязка и доступ к софту подтверждены до покупки донора. Подробно — `hv-bloki-bms-razborka.md` и раздел доноров в `kitayskie-ev-diagnostika-remont.md`.
- Перед приговором батарее: разбежка на краях SOC, температуры, SOH честным методом, а не по цифре на приборке. Подробно — `batarei-yacheyki.md`.

## Ключевые слова для поиска

Китайские электромобили, китайские электрички, BYD, Atto 3, Yuan Plus, Dolphin, Seal, Han, Tang, Song Plus DM-i, Qin Plus DM-i, Seagull, Blade, LFP, Geely, Belgee, Geometry, EX5, Galaxy E5, Zeekr 001, Zeekr X, Zeekr 7X, Lynk, Voyah Free, Voyah Dream, Li Auto, Lixiang, L9, L7, Aito, Huawei, Changan, Deepal S07, Avatr, Chery PHEV, Omoda, Jaecoo, Exeed, Haval, Ora, Wey, Tank Hi4, MG4, MG ZS EV, Marvel R, Dongfeng, Forthing, Nammi, Hongqi, GAC Aion, NIO, XPeng, Leapmotor, Neta, Wuling, GB/T, GBT, CCS2, Type 2, переходник, V2L, Malanka, зарядка китайская, нет READY, изоляция, BMS, 800 вольт, cell-to-pack, аккаунт, SIM, OTA, серый пригон, китайский рынок.

Идея: Геннадий Веренич · Реализация: Muse
