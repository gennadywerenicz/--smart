#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Калькулятор базовой электроники (курс «Электроника с нуля»).

Чистый Python, без зависимостей. Все величины — в СИ:
напряжение В, ток А, сопротивление Ом, ёмкость Ф, индуктивность Гн,
частота Гц, мощность Вт, температура °C, тепловое сопротивление °C/Вт.

Запуск:  python3 elektronika_calc.py
Печатает примеры и гоняет selftest на assert; в конце — OK.
"""

import math

C_LIGHT = 299_792_458.0  # скорость света, м/с


# ---------------------------------------------------------------- Ом, мощность
def voltage(i, r):
    """U = I * R."""
    return i * r


def current(u, r):
    """I = U / R."""
    return u / r


def resistance(u, i):
    """R = U / I."""
    return u / i


def power_ui(u, i):
    """P = U * I."""
    return u * i


def power_i2r(i, r):
    """P = I^2 * R (нагрев проводника/контакта)."""
    return i * i * r


def power_u2r(u, r):
    """P = U^2 / R."""
    return u * u / r


# ---------------------------------------------------------------- Резисторы
def parallel(*rs):
    """Параллельное соединение: 1/R = 1/R1 + 1/R2 + ..."""
    return 1.0 / sum(1.0 / r for r in rs)


def series(*rs):
    """Последовательное соединение: R = R1 + R2 + ..."""
    return sum(rs)


def divider(u_in, r_top, r_bottom):
    """Делитель: r_top к питанию, r_bottom к земле. Возвращает U на средней точке."""
    return u_in * r_bottom / (r_top + r_bottom)


def divider_current(u_in, r_top, r_bottom):
    """Ток через делитель (без нагрузки на средней точке)."""
    return u_in / (r_top + r_bottom)


def led_resistor(u_supply, u_led, i_led):
    """Резистор последовательно со светодиодом: R = (Uпит - Uled) / I."""
    return (u_supply - u_led) / i_led


# ---------------------------------------------------------------- RC, реактивности, резонанс
def rc_tau(r, c):
    """Постоянная времени RC-цепи, с. За ~5*tau конденсатор заряжается почти полностью."""
    return r * c


def rc_cutoff(r, c):
    """Частота среза RC-фильтра (-3 дБ): f = 1 / (2*pi*R*C)."""
    return 1.0 / (2.0 * math.pi * r * c)


def xc(f, c):
    """Реактивное сопротивление конденсатора: Xc = 1 / (2*pi*f*C)."""
    return 1.0 / (2.0 * math.pi * f * c)


def xl(f, l):
    """Реактивное сопротивление катушки: XL = 2*pi*f*L."""
    return 2.0 * math.pi * f * l


def lc_resonance(l, c):
    """Резонансная частота LC-контура: f = 1 / (2*pi*sqrt(L*C))."""
    return 1.0 / (2.0 * math.pi * math.sqrt(l * c))


def cap_energy(c, u):
    """Энергия конденсатора: W = C*U^2/2, Дж."""
    return 0.5 * c * u * u


def ind_energy(l, i):
    """Энергия катушки: W = L*I^2/2, Дж."""
    return 0.5 * l * i * i


# ---------------------------------------------------------------- Стабилитрон, транзисторный ключ
def zener_resistor(u_in, u_zener, i_load, i_zener):
    """Балластный резистор стабилитрона.

    Через резистор течёт i_load + i_zener; i_zener выбирать с запасом
    над минимальным током стабилизации из даташита при максимальном i_load.
    """
    return (u_in - u_zener) / (i_load + i_zener)


def bjt_base_resistor(u_drive, u_be, i_collector, hfe, saturation_factor=3.0):
    """Резистор базы транзистора-ключа.

    Ток базы берём с запасом saturation_factor над i_collector/hfe,
    чтобы ключ гарантированно насыщался (а не работал в линейном режиме).
    """
    i_base = saturation_factor * i_collector / hfe
    return (u_drive - u_be) / i_base


# ---------------------------------------------------------------- MOSFET: потери и нагрев
def mosfet_conduction_loss(i, rds_on):
    """Потери проводимости MOSFET: P = I^2 * Rds(on). Rds(on) брать при своём Vgs и горячей температуре."""
    return i * i * rds_on


def mosfet_switching_loss(u, i, t_rise, t_fall, f):
    """Оценка потерь переключения: P ~ 0.5 * U * I * (tr + tf) * f."""
    return 0.5 * u * i * (t_rise + t_fall) * f


def junction_temp(t_ambient, p, rth_total):
    """Температура кристалла: Tj = Ta + P * Rth_суммарное."""
    return t_ambient + p * rth_total


def delta_t(p, rth):
    """Перегрев: dT = P * Rth."""
    return p * rth


def required_heatsink_rth(tj_max, t_ambient, p, rth_jc, rth_cs=0.3):
    """Максимально допустимое Rth радиатора (радиатор-воздух), °C/Вт.

    tj_max здесь — целевая температура кристалла с запасом, не паспортный предел.
    """
    return (tj_max - t_ambient) / p - rth_jc - rth_cs


# ---------------------------------------------------------------- Радио: длина волны
def wavelength(f):
    """Длина волны в вакууме: lambda = c / f, м."""
    return C_LIGHT / f


def quarter_wave(f, velocity_factor=0.95):
    """Четверть волны (штырь/противовес), м. velocity_factor ~0.95 для провода в воздухе."""
    return wavelength(f) / 4.0 * velocity_factor


# ---------------------------------------------------------------- Провода
def wire_resistance(length_m, section_mm2, rho=0.0175):
    """Сопротивление медного провода: R = rho * L / S. rho меди 0.0175 Ом*мм2/м."""
    return rho * length_m / section_mm2


def wire_voltage_drop(i, length_one_way_m, section_mm2):
    """Падение напряжения на кабеле туда-обратно (петля = 2 длины)."""
    return i * wire_resistance(2.0 * length_one_way_m, section_mm2)


# ---------------------------------------------------------------- Selftest и примеры
def _close(a, b, tol=1e-3):
    return math.isclose(a, b, rel_tol=tol)


def selftest():
    # Ом и мощность
    assert _close(voltage(0.03, 400), 12.0)            # катушка реле 12 В / 400 Ом = 30 мА
    assert _close(current(12, 400), 0.03)
    assert _close(resistance(12, 0.03), 400)
    assert _close(power_ui(12, 0.03), 0.36)
    assert _close(power_i2r(10, 0.05), 5.0)            # плохой контакт 50 мОм при 10 А = 5 Вт
    assert _close(power_u2r(12, 400), 0.36)

    # Резисторы и делитель
    assert _close(parallel(100, 100), 50)
    assert _close(parallel(10_000, 10_000, 10_000), 3333.333, 1e-3)
    assert _close(series(100, 220), 320)
    assert _close(divider(5.0, 10_000, 10_000), 2.5)
    assert _close(divider(3.3, 10_000, 10_000), 1.65)
    assert _close(divider_current(5.0, 10_000, 10_000), 0.00025)

    # Светодиод: 5 В, красный 2 В, 10 мА -> 300 Ом
    assert _close(led_resistor(5.0, 2.0, 0.010), 300)

    # RC: 10 кОм * 100 нФ = 1 мс; срез ~159 Гц
    assert _close(rc_tau(10_000, 100e-9), 1e-3)
    assert _close(rc_cutoff(10_000, 100e-9), 159.155, 1e-3)
    # Xc: 100 нФ на 1 кГц ~1592 Ом; XL: 10 мГн на 1 кГц ~62.8 Ом
    assert _close(xc(1000, 100e-9), 1591.55, 1e-3)
    assert _close(xl(1000, 10e-3), 62.83, 1e-3)
    # Резонанс: 10 мкГн + 100 пФ ~5.03 МГц
    assert _close(lc_resonance(10e-6, 100e-12), 5.0329e6, 1e-3)
    # Энергия: 1000 мкФ при 12 В = 0.072 Дж; 10 мГн при 1 А = 5 мДж
    assert _close(cap_energy(1000e-6, 12), 0.072)
    assert _close(ind_energy(10e-3, 1.0), 0.005)

    # Стабилитрон: 12 -> 5.1 В, нагрузка 20 мА, ток стабилитрона 10 мА -> 230 Ом
    assert _close(zener_resistor(12, 5.1, 0.020, 0.010), 230)
    # База: 3.3 В, Ube 0.7, Ic 100 мА, hfe 100, запас x3 -> Ib 3 мА, R ~867 Ом
    assert _close(bjt_base_resistor(3.3, 0.7, 0.100, 100), 866.667, 1e-3)

    # MOSFET: 10 А, Rds(on) 10 мОм -> 1 Вт; переключение 24 В/10 А, 100+100 нс, 20 кГц -> 0.48 Вт
    assert _close(mosfet_conduction_loss(10, 0.010), 1.0)
    assert _close(mosfet_switching_loss(24, 10, 100e-9, 100e-9, 20_000), 0.48)
    # Тепло: 20 Вт, Tj цель 125, Ta 50, Rjc 1.5, паста 0.3 -> радиатор <= 1.95 °C/Вт
    assert _close(required_heatsink_rth(125, 50, 20, 1.5, 0.3), 1.95)
    assert _close(junction_temp(50, 20, 3.75), 125)
    assert _close(delta_t(2, 60), 120)                 # TO-220 без радиатора: 2 Вт -> +120 °C

    # Радио: 433 МГц -> lambda ~0.692 м, четверть ~0.164 м с укорочением 0.95
    assert _close(wavelength(433e6), 0.6923, 1e-3)
    assert _close(quarter_wave(433e6), 0.1644, 1e-3)

    # Провод: 1.5 мм2, 5 м в одну сторону, 10 А -> падение ~1.17 В (раздел 10)
    assert _close(wire_voltage_drop(10, 5, 1.5), 1.1667, 1e-3)


def main():
    selftest()

    print("=== Примеры (цифры из разделов 10-11) ===")
    print(f"Катушка реле 12 В/400 Ом: I = {current(12, 400)*1000:.0f} мА, "
          f"P = {power_ui(12, current(12, 400)):.2f} Вт")
    print(f"Делитель 10к/10к от 5 В: {divider(5.0, 10_000, 10_000):.2f} В")
    print(f"LED 5 В, Vf=2 В, 10 мА: R = {led_resistor(5.0, 2.0, 0.010):.0f} Ом "
          f"(ближайший стандартный 300/330 Ом)")
    print(f"RC 10 кОм x 100 нФ: tau = {rc_tau(10_000, 100e-9)*1000:.1f} мс, "
          f"срез = {rc_cutoff(10_000, 100e-9):.0f} Гц")
    print(f"Резонанс 10 мкГн + 100 пФ: {lc_resonance(10e-6, 100e-12)/1e6:.2f} МГц")
    print(f"Стабилитрон 12->5.1 В (нагр. 20 мА + стаб. 10 мА): "
          f"R = {zener_resistor(12, 5.1, 0.020, 0.010):.0f} Ом")
    print(f"База ключа (3.3 В, Ic=100 мА, hfe=100, запас x3): "
          f"R = {bjt_base_resistor(3.3, 0.7, 0.100, 100):.0f} Ом -> 820 Ом")
    p_cond = mosfet_conduction_loss(10, 0.010)
    p_sw = mosfet_switching_loss(24, 10, 100e-9, 100e-9, 20_000)
    print(f"MOSFET 10 А, Rds=10 мОм: потери проводимости {p_cond:.2f} Вт, "
          f"переключения {p_sw:.2f} Вт")
    print(f"Радиатор под 20 Вт (Tj<=125, Ta=50, Rjc=1.5): "
          f"Rth <= {required_heatsink_rth(125, 50, 20, 1.5):.2f} °C/Вт")
    print(f"Кабель 1.5 мм2, 5 м, 10 А: падение {wire_voltage_drop(10, 5, 1.5):.2f} В")
    print(f"433 МГц: lambda = {wavelength(433e6):.3f} м, "
          f"четверть волны ~ {quarter_wave(433e6)*100:.1f} см")
    print("OK")


if __name__ == "__main__":
    main()
