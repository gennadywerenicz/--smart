#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Калькулятор платы: дорожка по току, падение, via, грубая цена заказа.

Идея: Геннадий Веренич · Реализация: Muse.
Запуск самопроверки: python3 kicad_calc.py
Цифры самопроверки сверены с примерами модуля 24-kicad-svoya-plata.

Честно о границах: ширина по току — приближение IPC-2221, оно
оптимистично против IPC-2152 и реальных условий (соседние дорожки,
корпус, обдув). В плату закладывается запас. Цена — ориентир порядка
для решения «2 или 4 слоя», а не смета фабрики: сверять на дату заказа.
"""
import math

RHO_CU = 1.724e-8   # удельное сопротивление меди при 20 °C, Ом·м
OZ_UM = 35.0        # толщина меди 1 oz, мкм


def track_width_mm(current_a, delta_t_c=10.0, copper_oz=1.0, external=True):
    """Ширина дорожки по току, мм. Приближение IPC-2221.

    I = k * dT^0.44 * A^0.725, где A — сечение в квадратных милах,
    k = 0.048 для внешнего слоя, 0.024 для внутреннего.
    Зачем: питание ведётся расчётом, а не «как сигнальная, только шире».
    """
    k = 0.048 if external else 0.024
    area_mil2 = (current_a / (k * delta_t_c ** 0.44)) ** (1 / 0.725)
    thick_mil = copper_oz * OZ_UM / 25.4        # 1 mil = 25,4 мкм
    return area_mil2 / thick_mil * 0.0254       # mil -> мм


def track_drop_mv(current_a, width_mm, length_mm, copper_oz=1.0):
    """Падение напряжения на дорожке, мВ.

    Зачем: дорожка может не греться, но просаживать питание 3,3 В
    на 100+ мВ под нагрузкой — сбросы МК ищут потом в прошивке.
    """
    area_m2 = width_mm * 1e-3 * copper_oz * OZ_UM * 1e-6
    resistance = RHO_CU * length_mm * 1e-3 / area_m2
    return current_a * resistance * 1000


def via_current_a(drill_mm=0.3, plating_um=25.0, delta_t_c=10.0):
    """Ток одного переходного отверстия порядком, А.

    Сечение стенки отверстия pi*d*t подставляется в ту же формулу
    IPC-2221 с коэффициентом внутреннего слоя. Зачем: питание и тепло
    через одно via 0,3 мм не таскают, ставят 2-4 параллельно.
    """
    area_mm2 = math.pi * drill_mm * plating_um / 1000
    area_mil2 = area_mm2 / 0.0254 ** 2
    return 0.024 * delta_t_c ** 0.44 * area_mil2 ** 0.725


def order_estimate_usd(width_mm, height_mm, qty, layers=2, enig=False):
    """Грубая цена плат без доставки и сборки, доллары. Ориентир!

    Модель порядка: настройка производства + цена за площадь.
    2 слоя: 5 $ + 0,04 $/см2 за плату; 4 слоя: 15 $ + 0,12 $/см2;
    ENIG добавляет 50%. Реальная фабрика, акции, доставка и таможня
    двигают итог в разы — сверять need_manual на дату заказа.
    """
    area_cm2 = width_mm * height_mm / 100
    if layers <= 2:
        total = 5 + qty * area_cm2 * 0.04
    else:
        total = 15 + qty * area_cm2 * 0.12
    return total * 1.5 if enig else total


def _close(a, b, tol=0.05):
    assert abs(a - b) <= tol, (a, b)


def selftest():
    # Таблица главы 02: внешний слой, 1 oz, нагрев 10 °C
    _close(track_width_mm(0.5), 0.12, 0.02)
    _close(track_width_mm(1.0), 0.30, 0.02)
    _close(track_width_mm(2.0), 0.78, 0.03)
    _close(track_width_mm(3.0), 1.37, 0.03)
    _close(track_width_mm(5.0), 2.77, 0.05)
    # Внутренний слой при том же токе шире внешнего: тепло хуже уходит
    assert track_width_mm(1.0, external=False) > 2 * track_width_mm(1.0)
    # Падение на 100 мм при 1 А из главы 02
    _close(track_drop_mv(1.0, 1.0, 100), 49, 2)
    _close(track_drop_mv(1.0, 0.25, 100), 197, 5)
    # Одно via 0,3 мм — порядок 0,9 А, для питания ставят несколько
    _close(via_current_a(0.3), 0.9, 0.1)
    assert via_current_a(0.5) > via_current_a(0.3)
    # Worked example главы 03: 50x50 мм, 10 шт
    _close(order_estimate_usd(50, 50, 10, layers=2), 15, 0.1)
    _close(order_estimate_usd(50, 50, 10, layers=4), 45, 0.1)
    _close(order_estimate_usd(50, 50, 10, layers=2, enig=True), 22.5, 0.1)
    print("kicad_calc selftest OK")
    for amps in (0.5, 1, 2, 3, 5):
        print(f"{amps} А: дорожка от {track_width_mm(amps):.2f} мм "
              f"(в плату с запасом шире)")
    print(f"Падение 1 А на 1 мм x 100 мм: {track_drop_mv(1, 1, 100):.0f} мВ")
    print(f"Via 0,3 мм: ~{via_current_a(0.3):.1f} А порядком, ставить 2-4")
    print(f"50x50 мм 10 шт: 2 слоя ~{order_estimate_usd(50,50,10,2):.0f} $, "
          f"4 слоя ~{order_estimate_usd(50,50,10,4):.0f} $ (ориентир)")


if __name__ == "__main__":
    selftest()
