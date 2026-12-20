# Примеры приёмов

← [Сборник приёмов](../README.md)

Здесь лежит код, на который ссылаются файлы сборника. Всё — чистая
логика без HAL: её можно собрать и прогнать на обычном компьютере,
железо для проверки не нужно.

`priemy_logic.h/.c` — сами приёмы: интерполяция, EMA Q4, oversampling,
гистерезис, счётчик FAULT, линейная рампа, PID с anti-windup, debounce.
`test_priemy_logic.c` — host-тесты к ним.

Проверка:

```sh
gcc -std=c11 -Wall -Wextra -Werror priemy_logic.c test_priemy_logic.c -o /tmp/test_priemy
/tmp/test_priemy
```

Полная логика ТЗ с таблицами датчиков и состояниями —
в [примерах уроков ТЗ](../../06-projects/termokontroller-tz/tz1-tz2/examples/README.md).
Аппаратной проверки примеров не было: тесты проверяют логику, а не
поведение на реальном датчике и моторе.
