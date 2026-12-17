# 14. Логика на C: структуры, буферы, состояния

Идея и исходники: Геннадий Веренич (Gennady Werenicz).

Отдельный модуль-шпаргалка: как оформлять логику прошивки, чтобы
состояние не расползалось по глобальным переменным, а код можно было
проверять host-тестами до железа. Это не учебник языка C целиком и не
замена модулю 11 про память: здесь структуры, массивы, кольцевой
буфер, стек, условия, циклы, время и конечный автомат.

## Маршрут

| Раздел | Вопрос | Файл |
|---|---|---|
| 01 | Когда структура, когда массив, как передавать и где `const`/`NULL`/`size_t`? | [01-struktury-massivy.md](01-struktury-massivy.md) |
| 02 | Как сделать SPSC ring без гонок и не потерять один слот? | [02-koltsevoy-bufer.md](02-koltsevoy-bufer.md) |
| 03 | Когда нужен стек LIFO и как не выйти за границы? | [03-stek.md](03-stek.md) |
| 04 | Guard clause, гистерезис, debounce, циклы, таймауты и переполнение времени | [04-usloviya-cikly-vremya.md](04-usloviya-cikly-vremya.md) |
| 05 | `enum`, state machine, wire-format пакета и шаблон модуля `.h/.c` | [05-state-machine-shablon-modulya.md](05-state-machine-shablon-modulya.md) |
| Примеры | Чистая логика и host-тесты | [examples/README.md](examples/README.md) |

## Ключевые слова поиска

C logic, struct, config vs state, const pointer, NULL check, size_t,
array count, span, enum state, state machine, guard clause, hysteresis,
debounce, timeout, uint32_t wraparound, periodic schedule, SPSC,
ring buffer, circular buffer, head tail, count, capacity N, atomic,
memory_order_acquire, memory_order_release, volatile is not atomic,
stack LIFO, packet padding, wire format, little endian, serialization,
pdMS_TO_TICKS, FreeRTOS delay, host tests.

## Вердикт аудита исходника

Ценно: состояние в структуре, передача по указателю, массив с длиной,
ring для потока, enum+switch, ранние возвраты, гистерезис, debounce,
таймауты и шаблон модуля.

Исправлено: `volatile` не делает SPSC ring безопасным; в примере с
`next == tail` ёмкость была `N-1`, а не `N`; индексы `uint8_t` ломаются
при размере больше 255 и при переполнении; структура пакета не является
wire-format из-за padding и endianness; состояние в структуре должно
быть `enum`, а не `uint8_t` с магическими числами; getter/setter на
каждое поле не догма; debounce одним интервалом не равен устойчивому
состоянию; время сравнивается вычитанием `now - start`, а не сложением
дедлайна; задержка FreeRTOS пишется `pdMS_TO_TICKS(10)`, а не делением
на `portTICK_PERIOD_MS`.

Аппаратного теста модуля не было: логика проверена host-тестами.
