#!/usr/bin/env python3
"""Калькулятор батареи и сна: заряд за цикл, срок, тепло, панель.

Идея: Геннадий Веренич · Реализация: Muse

Чистый Python без зависимостей. Все функции считают заряд и энергию,
а не «ток вообще»: батарея расходуется миллиампер-часами, поэтому
каждая фаза цикла задаётся парой (ток мА, длительность с).
Цифры в selftest — те же, что в тексте модуля (пример «Кирпич»).
"""


def charge_mah(current_ma, seconds):
    """Заряд фазы в мА·ч: ток, умноженный на время.

    Зачем отдельно: бюджет строится суммой фаз, и каждая фаза должна
    считаться одинаково, без ручных /3600 по всему коду.
    """
    return current_ma * seconds / 3600.0


def cycle_charge_mah(phases):
    """Заряд полного цикла «сон -> работа -> сон» в мА·ч.

    phases: список пар (ток_мА, длительность_с) по всем фазам цикла,
    включая сон. Сон нельзя забывать: он длится дольше всех.
    """
    return sum(charge_mah(i, t) for i, t in phases)


def usable_mah(capacity_mah, usable_frac=0.8, cold_frac=1.0):
    """Usable ёмкость: номинал с дерating на отсечку и холод.

    usable_frac 0,7-0,85 — не разряжаем до абсолютного нуля;
    cold_frac — доля отдачи на холоде (например 0,6 при -20 C
    порядком для лития, точная цифра — даташит банки).
    """
    return capacity_mah * usable_frac * cold_frac


def lifetime_days(capacity_mah, phases, cycles_per_day,
                  usable_frac=0.8, cold_frac=1.0,
                  self_discharge_pct_per_month=0.0):
    """Срок в сутках: usable / (заряд циклов + саморазряд за сутки).

    Саморазряд добавляется отдельной строкой: при редких пробуждениях
    он становится главным расходом, и без него срок врёт в разы.
    """
    q_day = cycle_charge_mah(phases) * cycles_per_day
    q_day += capacity_mah * self_discharge_pct_per_month / 100.0 / 30.0
    return usable_mah(capacity_mah, usable_frac, cold_frac) / q_day


def avg_current_ma(phases, period_s):
    """Средний ток цикла в мА: заряд цикла, делённый на период.

    Зачем: средний ток сравнивают с саморазрядом и quiescent
    стабилизатора — видно, кто главный потребитель.
    """
    return cycle_charge_mah(phases) * 3600.0 / period_s


def sleep_current_for_lifetime_ua(capacity_mah, target_days,
                                  active_phases, cycles_per_day,
                                  usable_frac=0.8):
    """Какой ток сна допустим под целевой срок, в мкА.

    Обратная задача: из usable вычитаем заряд актива за весь срок,
    остаток делим на суммарное время сна. Отрицательный результат —
    честный ответ «актив сам съедает батарею, сон уже ни при чём».
    """
    period_s = 86400.0 / cycles_per_day
    active_s = sum(t for _, t in active_phases)
    sleep_s_per_cycle = period_s - active_s
    q_active_total = (cycle_charge_mah(active_phases)
                      * cycles_per_day * target_days)
    q_left = usable_mah(capacity_mah, usable_frac) - q_active_total
    sleep_hours_total = sleep_s_per_cycle * cycles_per_day * target_days / 3600.0
    return q_left / sleep_hours_total * 1000.0  # мА -> мкА


def tp4056_heat_w(v_in, v_battery, i_charge_a):
    """Тепло линейного зарядника TP4056 в ваттах: (Vвх - Vбанки) * I.

    Зачем: это тепло греет корпус и соседнюю банку; по нему выбирают
    ток заряда и медную площадь, а не удивляются отключению по
    температуре.
    """
    return (v_in - v_battery) * i_charge_a


def panel_wp(load_wh_per_day, peak_sun_hours, chain_eff=0.7):
    """Нужная мощность панели Wp под суточную нагрузку.

    peak_sun_hours — пиковые солнечные часы худшего месяца, а не
    лета; chain_eff — КПД цепочки панель->зарядник->банка->нагрузка.
    Результат — теоретический минимум, практический запас x2-5
    закладывает проектировщик под снег, тень и пасмурную серию.
    """
    return load_wh_per_day / (peak_sun_hours * chain_eff)


def load_wh_per_day(q_mah_per_day, v_battery_avg=3.7):
    """Энергия нагрузки в Вт·ч/сут из заряда: панель считается по энергии."""
    return q_mah_per_day / 1000.0 * v_battery_avg


if __name__ == "__main__":
    # Пример «Кирпич» из 01: актив 2 с при 120 мА, сон 598 с при
    # 20 мкА, цикл 10 мин (144/сут), 18650 2600 мА·ч, usable 80%.
    kirpich = [(120.0, 2.0), (0.020, 598.0)]
    q_cycle = cycle_charge_mah(kirpich)
    assert abs(q_cycle - 0.0700) < 0.0001, q_cycle
    assert abs(q_cycle * 144 - 10.08) < 0.01
    assert abs(avg_current_ma(kirpich, 600.0) - 0.42) < 0.01
    days = lifetime_days(2600, kirpich, 144, usable_frac=0.8)
    assert abs(days - 206) < 1, days
    # С саморазрядом 1,5%/мес срок честно падает примерно до 183 суток.
    days_sd = lifetime_days(2600, kirpich, 144, usable_frac=0.8,
                            self_discharge_pct_per_month=1.5)
    assert abs(days_sd - 183) < 1, days_sd
    # AMS1117: сон платы 5 мА вместо 20 мкА — полгода превращаются
    # примерно в 16 суток при том же активе.
    ams = [(120.0, 2.0), (5.0, 598.0)]
    assert abs(lifetime_days(2600, ams, 144, usable_frac=0.8) - 16) < 1
    # Пробуждение каждую минуту: около 22 суток.
    assert abs(lifetime_days(2600, [(120.0, 2.0), (0.020, 58.0)],
                             1440, usable_frac=0.8) - 22) < 1
    # Обратная задача: под срок 206 суток допустимый сон — те же ~20 мкА.
    i_sleep = sleep_current_for_lifetime_ua(
        2600, 206, [(120.0, 2.0)], 144, usable_frac=0.8)
    assert abs(i_sleep - 20) < 2, i_sleep
    # Тепло TP4056: 5 В вход, банка 3,7 В, ток 1 А -> 1,3 Вт.
    assert abs(tp4056_heat_w(5.0, 3.7, 1.0) - 1.3) < 1e-9
    assert abs(tp4056_heat_w(5.0, 3.0, 1.0) - 2.0) < 1e-9
    # Панель под «Кирпич» зимой: ~42 мВт·ч/сут, PSH 0,7, КПД 0,7
    # -> теоретически около 0,086 Вт; практически берут 0,5-1 Вт.
    e_day = load_wh_per_day(10.08 + 1.3)  # нагрузка + саморазряд
    assert abs(e_day - 0.042) < 0.001, e_day
    assert abs(panel_wp(e_day, 0.7, 0.7) - 0.086) < 0.005
    # Холодный дерating: usable 80% и холод 60% от 2600 -> 1248 мА·ч.
    assert abs(usable_mah(2600, 0.8, 0.6) - 1248) < 1e-9

    print(f"Кирпич: Qцикл={q_cycle:.4f} мА·ч, "
          f"Qсут={q_cycle * 144:.2f} мА·ч, срок={days:.0f} сут "
          f"(с саморазрядом {days_sd:.0f} сут)")
    print(f"TP4056 тепло в середине заряда: "
          f"{tp4056_heat_w(5.0, 3.7, 1.0):.1f} Вт; "
          f"панель зимой теоретически {panel_wp(e_day, 0.7, 0.7):.3f} Вт")
    print("selftest OK")
