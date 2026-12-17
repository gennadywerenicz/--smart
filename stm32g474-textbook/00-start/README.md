# 00. Старт: метод разработки

Ключевые слова: алгоритм, метод, маршрут электронщика, мотор, АВР,
автоматический ввод резерва, шпаргалка, расчёты, PLL, ШИМ, dead time,
ADC, watchdog.

## Оглавление

- [`ALGORITM-G474.md`](ALGORITM-G474.md) — главный документ учебника:
  словарь, шаги от бумаги до приёмки, сквозной пример термоконтроллера
  ТЗ-1, практические нюансы по шагам, чек-лист перед включением нагрузки.
  Читать первым.
- [`elektronshik/README.md`](elektronshik/README.md) — отдельный маршрут
  для инженера-электронщика с базовой Си: мотор и АВР без свалки в один
  файл.
  - [`elektronshik/01-marshrut-motor-avr.md`](elektronshik/01-marshrut-motor-avr.md)
    — порядок работ, состояния АВР и мотора, защиты и приёмка.
  - [`elektronshik/02-shpargalka-g474.md`](elektronshik/02-shpargalka-g474.md)
    — что держать в голове про G474: ядро, память, такты, GPIO/AF, ADC,
    watchdog, BOR, токи.
  - [`elektronshik/03-raschety.md`](elektronshik/03-raschety.md) — формулы
    и проверенные примеры PLL, ШИМ, DTG, ADC/ACS712, UART, IWDG.
  - [`elektronshik/examples/`](elektronshik/examples/) — калькулятор
    расчётов и тесты.

Дальше — модули по маршруту из корневого README.
