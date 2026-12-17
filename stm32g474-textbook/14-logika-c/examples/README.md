# Примеры модуля 14

Чистая логика без GPIO и RTOS: структура глаза, массив, SPSC ring,
стек, debounce, гистерезис, время, state machine и сериализация
пакета.

Файлы:

- `logic_patterns.h` — публичные типы и API;
- `logic_patterns.c` — реализация;
- `test_logic_patterns.c` — host-тесты.

Сборка и запуск:

```sh
gcc -std=c11 -Wall -Wextra -Werror   logic_patterns.c test_logic_patterns.c -o /tmp/test_logic_patterns
/tmp/test_logic_patterns
```

Тесты проверяют полную ёмкость ring на все N слотов, переполнение
счётчиков head/tail, стек, debounce, гистерезис, переполнение времени,
поиск в массиве, переходы автомата и wire-format пакета.

Аппаратного теста не было. Атомики SPSC на целевой платформе надо
проверить на lock-free и соответствие модели ISR/задача/ядра.
