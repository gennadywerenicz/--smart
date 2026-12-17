#!/usr/bin/env python3
"""Бюджет проекта кружка: детали + доставка + запас + общие расходы.

Цены проверяются на дату закупки. Валюта — параметр, не зашита в код.
Запас выбирают по риску: повтор известной платы ~10%, первая силовая
плата 30-50% или запасной комплект ключей отдельной строкой.
"""

CURRENCY = "BYN"  # поменять под свои цены

PARTS = [
    # название, цена за штуку, количество
    ("плата G474", 80.0, 1),
    ("MOSFET", 5.0, 6),
    ("ESP32", 25.0, 1),
    ("шунт", 2.0, 3),
    ("резисторы/конденсаторы, набор", 20.0, 1),
]
DELIVERY = 30.0        # доставка и возможные платежи при получении
SHARED = 0.0           # доля общих стендов/инструментов, если считаем её сюда
RESERVE_PCT = 20.0     # запас на брак, по риску проекта
LIMIT = 200.0          # лимит кружка на проект


def total(parts=PARTS, delivery=DELIVERY, shared=SHARED,
          reserve_pct=RESERVE_PCT):
    parts_sum = sum(price * qty for _, price, qty in parts)
    reserve = (parts_sum + delivery) * reserve_pct / 100.0
    return parts_sum, reserve, parts_sum + delivery + shared + reserve


def main():
    parts_sum, reserve, grand = total()
    print(f"Детали:   {parts_sum:.2f} {CURRENCY}")
    print(f"Доставка: {DELIVERY:.2f} {CURRENCY}")
    print(f"Общие:    {SHARED:.2f} {CURRENCY}")
    print(f"Запас {RESERVE_PCT:.0f}%: {reserve:.2f} {CURRENCY}")
    print(f"Итого:    {grand:.2f} {CURRENCY}")
    print(f"Лимит:    {LIMIT:.2f} {CURRENCY}")
    if grand <= LIMIT:
        print(f"ХВАТАЕТ, остаток {LIMIT - grand:.2f} {CURRENCY}")
    else:
        print(f"НЕ ХВАТАЕТ {grand - LIMIT:.2f} {CURRENCY}: "
              "убрать лишнее, взять дешевле или делить на этапы")


if __name__ == "__main__":
    main()
