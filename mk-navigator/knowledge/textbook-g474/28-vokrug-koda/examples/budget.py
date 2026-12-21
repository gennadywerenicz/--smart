#!/usr/bin/env python3
"""Бюджет проекта цифрами: BOM + доставка + запас + время + цена часа.

Цены проверяются на дату закупки, валюта — параметр. Запас по риску:
повтор известной платы ~10%, первая силовая 30-50% или запасной
комплект ключей отдельной строкой BOM. Время считаем честно: своё
время тоже деньги, иначе «дешёвый» проект съедает месяц вечеров.

Запуск: python3 budget.py   (цифры ниже — пример, поменять под проект)
"""
CURRENCY = "BYN"  # поменять под свои цены

# BOM одного изделия: название, цена за штуку, количество на изделие
PARTS = [
    ("плата G474 (Nucleo)", 80.0, 1),
    ("MOSFET", 5.0, 6),
    ("ESP32-C3 модуль", 25.0, 1),
    ("шунт", 2.0, 3),
    ("резисторы/конденсаторы, набор", 20.0, 1),
    ("корпус, разъёмы, кабель", 15.0, 1),
]
DELIVERY = 30.0        # доставка + возможные платежи при получении, на заказ
SHARED = 0.0           # доля общих стендов/инструментов, если вешаем сюда
RESERVE_PCT = 20.0     # запас на брак/переделки, по риску
LIMIT = 250.0          # лимит денег на проект (без своего времени)

UNITS = 1              # сколько изделий делаем (серия делит доставку/разработку)
HOURS_DEV = 40.0       # разработка: схема, плата, прошивка, отладка, доки
HOURS_PER_UNIT = 2.0   # сборка+проверка одного изделия
RATE_PER_HOUR = 25.0   # цена часа: сколько стоит твой час, честно
MARGIN_PCT = 30.0      # наценка, если изделие продаётся


def calc(parts=PARTS, delivery=DELIVERY, shared=SHARED,
         reserve_pct=RESERVE_PCT, units=UNITS, hours_dev=HOURS_DEV,
         hours_per_unit=HOURS_PER_UNIT, rate=RATE_PER_HOUR,
         margin_pct=MARGIN_PCT):
    """Возвращает dict со всеми частями; чистая функция, тестируется."""
    bom_one = sum(price * qty for _, price, qty in parts)
    hardware = bom_one * units + delivery + shared
    reserve = hardware * reserve_pct / 100.0
    hours = hours_dev + hours_per_unit * units
    labor = hours * rate
    total = hardware + reserve + labor
    per_unit = total / units
    price = per_unit * (1 + margin_pct / 100.0)
    return {
        "bom_one": bom_one, "hardware": hardware, "reserve": reserve,
        "hours": hours, "labor": labor, "total": total,
        "per_unit": per_unit, "price": price,
        "cash": hardware + reserve,  # живые деньги без своего времени
    }


def main():
    r = calc()
    print(f"BOM одного изделия: {r['bom_one']:.2f} {CURRENCY} x {UNITS} шт")
    print(f"Железо+доставка+общие: {r['hardware']:.2f} {CURRENCY}")
    print(f"Запас {RESERVE_PCT:.0f}%: {r['reserve']:.2f} {CURRENCY}")
    print(f"Живые деньги итого: {r['cash']:.2f} {CURRENCY} "
          f"(лимит {LIMIT:.2f})")
    print("ХВАТАЕТ" if r["cash"] <= LIMIT else
          f"НЕ ХВАТАЕТ {r['cash'] - LIMIT:.2f}: урезать, дешевле, этапы")
    print(f"Время: {r['hours']:.1f} ч "
          f"(разработка {HOURS_DEV:.0f} + {HOURS_PER_UNIT:.1f}/шт) "
          f"x {RATE_PER_HOUR:.2f}/ч = {r['labor']:.2f} {CURRENCY}")
    print(f"Полная себестоимость: {r['total']:.2f} {CURRENCY}, "
          f"на изделие {r['per_unit']:.2f}")
    print(f"Цена с наценкой {MARGIN_PCT:.0f}%: {r['price']:.2f} "
          f"{CURRENCY}/шт")
    # Чувствительность: что будет при серии 10 шт (разработка делится).
    r10 = calc(units=10)
    print(f"Для сравнения серия 10 шт: себестоимость/шт "
          f"{r10['per_unit']:.2f}, цена {r10['price']:.2f} {CURRENCY}")


if __name__ == "__main__":
    main()
