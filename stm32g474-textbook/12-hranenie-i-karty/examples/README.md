# Примеры модуля 12

[К индексу модуля](../README.md)

- `partitions-example.csv` — минимальный фрагмент таблицы разделов с
  NVS из раздела 01. Размер NVS считать по проекту.
- `storage_choice.c/.h` — чистая логика выбора хранилища и
  SD-интерфейса, `test_storage_choice.c` — host-тесты.

Проверка:

```sh
gcc -Wall -Wextra -Werror storage_choice.c test_storage_choice.c -o /tmp/test_storage_choice
/tmp/test_storage_choice
```

Фрагменты ESP-IDF из разделов 01 и 04 — образцы вызовов, не готовая
прошивка: пины, питание карты и подтяжки задаёт схема платы.
Аппаратного теста не было.
