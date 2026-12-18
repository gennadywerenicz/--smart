# 15. Приёмы: сборник из ТЗ-1…ТЗ-6

Идея и исходники: Геннадий Веренич (Gennady Werenicz).

Представь: вентилятор щёлкает на границе 60° туда-сюда каждую секунду.
Или температура на дисплее прыгает 54,8 → 55,3 → 54,9, хотя в комнате
ничего не менялось. Или нагреватель с вентилятором включены одновременно
и честно борются друг с другом за счёт электричества. Всё это — не
поломки железа. Это отсутствие маленьких приёмов, которые в прошивке
стоят по пять строк, а без них прибор ведёт себя как нервный.

Здесь собраны такие переносимые приёмы из термоконтроллера ТЗ-1…ТЗ-6.
Каждый файл устроен одинаково: сначала простая картина и пример с
цифрами, потом формула или механизм, потом код, в конце — тонкости и
типичные ошибки. Подробности, схемы и полная логика остаются в
[уроках ТЗ](../06-projects/termokontroller-tz/tz1-tz2/README.md);
этот сборник — шпаргалка «вспомнить приём и унести в свой проект».

Не знаешь, какой файл нужен, — ищи по симптому:

## Быстрый поиск по симптому

| Симптом | Приём | Файл |
|---|---|---|
| Значение между точками таблицы | линейная интерполяция, цена деления | [01](01-interpolyaciya-cena-deleniya.md) |
| Дробь теряется в целых числах | fixed-point: сначала умножить, потом делить | [02](02-fixed-point.md) |
| Стрелка/показание дёргается от шума | EMA — демпфер | [03](03-ema-oversampling.md) |
| Не хватает разрешения АЦП | oversampling при шуме/dither | [03](03-ema-oversampling.md) |
| Выход щёлкает на границе | гистерезис | [04](04-gisterezis-mertvaya-zona-fault.md) |
| Нагреватель и вентилятор дерутся | мёртвая зона + взаимная блокировка | [04](04-gisterezis-mertvaya-zona-fault.md) |
| Датчик отвалился | FAULT, безопасное состояние, самовосстановление по N замерам | [04](04-gisterezis-mertvaya-zona-fault.md) |
| Два датчика расходятся | среднее для регулирования, максимум для защиты | [05](05-srednee-maksimum-rampa.md) |
| Выход прыгает рывком | рампа / slew-rate | [05](05-srednee-maksimum-rampa.md) |
| Надо держать ровно задание | PID и его настройка | [06](06-pid-nastroyka.md), подробно [10](10-pid-tau-podrobno/README.md) |
| Ёлка вложенных if | state machine, guard clause | [07](07-state-machine-debounce.md) |
| Одно нажатие считается пять раз | debounce устойчивым состоянием | [07](07-state-machine-debounce.md) |
| Непонятны `*`, `&`, `(uint32_t*)` | указатели, касты, адрес массива для DMA | [08](08-ukazateli-kasty-dma-fayly.md) |
| Один файл на 800 строк | разбивка по файлам .h/.c | [08](08-ukazateli-kasty-dma-fayly.md) |
| Выбросы, задержка, нелинейность поверх PID | медиана, Калман, feedforward, каскад, gain scheduling, Smith, fuzzy, autotune | [09](09-tau-dlya-mk.md), подробно [10](10-pid-tau-podrobno/README.md) |

## Файлы

1. [Линейная интерполяция и цена деления](01-interpolyaciya-cena-deleniya.md)
2. [Fixed-point без float](02-fixed-point.md)
3. [EMA и oversampling](03-ema-oversampling.md)
4. [Гистерезис, мёртвая зона, FAULT](04-gisterezis-mertvaya-zona-fault.md)
5. [Среднее против максимума, рампа](05-srednee-maksimum-rampa.md)
6. [PID и настройка](06-pid-nastroyka.md)
7. [State machine и debounce](07-state-machine-debounce.md)
8. [Указатели, касты, DMA, файлы проекта](08-ukazateli-kasty-dma-fayly.md)
9. [ТАУ-ништяки для МК](09-tau-dlya-mk.md)
10. [PID и ТАУ подробно: модель, формы, структуры, устойчивость](10-pid-tau-podrobno/README.md)
11. [Примеры и тесты](examples/README.md)

Ключевые слова: интерполяция, цена деления, наклон, кусочно-линейная,
fixed-point, промилле, сотые градуса, Q4, Q8, EMA, alpha, tau,
oversampling, dither, гистерезис, мёртвая зона, FAULT, самовосстановление,
среднее, максимум, расхождение датчиков, рампа, slew-rate, PID, Kp, Ki, Kd,
anti-windup, state machine, debounce, указатель, каст, DMA, scan, .h, .c, ТАУ,
медианный фильтр, Калман, feedforward, каскадный PID, gain scheduling,
rate limiter, bumpless, Smith predictor, fuzzy, autotune, FOPDT, ISA,
parallel, series, Tustin, back-calculation, setpoint weighting, SIMC,
Tyreus-Luyben, lead-lag, phase margin, gain margin, IAE, ISE.

Статус: примеры — чистая логика с host-тестами. Аппаратной проверки
сборника не было; пины, таблицы и пороги задаёт конкретный проект.
