#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Калькулятор периферии вокруг МК: энкодер, шаговик, серва, экран, шина.

Идея: Геннадий Веренич · Реализация: Muse
Чистый Python без зависимостей. Запуск: python3 periferiya_calc.py
Самопроверка assert цифрами из текста модуля 25.
"""


def encoder_cpr(ppr, x4=True):
    """Отсчётов на оборот: PPR (импульсов на канал) x4 в квадратурном режиме."""
    return ppr * 4 if x4 else ppr


def encoder_rpm_max(cpr, max_count_hz):
    """Предел оборотов по частоте счёта таймера/прерываний."""
    return max_count_hz / cpr * 60.0


def stepper_steps_per_rev(step_deg=1.8, microstep=16):
    return 360.0 / step_deg * microstep


def stepper_rpm(step_hz, step_deg=1.8, microstep=16):
    return step_hz / stepper_steps_per_rev(step_deg, microstep) * 60.0


def stepper_vref_a4988(i_trip_a, r_sense_ohm=0.1):
    """A4988: I_trip = Vref / (8 * R_sense). Возвращает Vref, В."""
    return i_trip_a * 8.0 * r_sense_ohm


def servo_pulse_us(angle_deg, min_us=1000.0, max_us=2000.0, span_deg=180.0):
    return min_us + (max_us - min_us) * angle_deg / span_deg


def servo_timer_ticks(pulse_us, timer_hz=1_000_000):
    """Тики таймера на импульс сервы; при 1 МГц тик = 1 мкс."""
    return pulse_us * timer_hz / 1e6


def frame_bytes(width, height, bits_per_pixel=1):
    return width * height * bits_per_pixel // 8


def i2c_frame_ms(n_bytes, bus_hz=400_000):
    """Время передачи: 9 бит на байт с ACK, старт/адрес пренебрегаем."""
    return n_bytes * 9 / bus_hz * 1000.0


def spi_frame_ms(n_bytes, bus_hz=20_000_000):
    return n_bytes * 8 / bus_hz * 1000.0


def i2c_pullup_ohm(vcc=3.3, sink_ma=3.0):
    """Нижняя граница подтяжки по току стока; верхняя — по ёмкости шины."""
    return vcc / (sink_ma / 1000.0)


def i2c_pullup_max_ohm(bus_pf=200.0, rise_ns=300.0):
    """Rmax = t_rise / (0.8473 * C_bus), быстрый режим 400 кГц."""
    return rise_ns * 1e-9 / (0.8473 * bus_pf * 1e-12)


def level_divider(v_in=5.0, r_top=10_000.0, r_bot=20_000.0):
    """Делитель 5 В -> вход 3,3 В; ток делителя отдельной цифрой."""
    v_out = v_in * r_bot / (r_top + r_bot)
    i_ua = v_in / (r_top + r_bot) * 1e6
    return v_out, i_ua


def ds18b20_resolution_ms(bits=12):
    return {9: 93.75, 10: 187.5, 11: 375.0, 12: 750.0}[bits]


def selftest():
    # Энкодер EC11: 20 PPR -> 80 отсчётов/оборот в x4
    assert encoder_cpr(20) == 80
    # Оптический 600 PPR -> 2400 CPR; счёт 100 кГц -> 2500 об/мин
    assert encoder_cpr(600) == 2400
    assert abs(encoder_rpm_max(2400, 100_000) - 2500.0) < 1e-6
    # Шаговик 1,8 град, микрошаг 16 -> 3200 шагов/оборот; 3200 Гц = 60 об/мин
    assert stepper_steps_per_rev() == 3200
    assert abs(stepper_rpm(3200) - 60.0) < 1e-6
    # A4988, R_sense 0,1 Ом, ток 1 А -> Vref 0,8 В
    assert abs(stepper_vref_a4988(1.0) - 0.8) < 1e-9
    # Серва: 90 град -> 1500 мкс; таймер 1 МГц -> 1500 тиков
    assert servo_pulse_us(90) == 1500.0
    assert servo_timer_ticks(1500) == 1500.0
    # OLED 128x64 монохром: кадр 1024 байта; I2C 400 кГц ~23 мс, SPI 20 МГц ~0,41 мс
    assert frame_bytes(128, 64, 1) == 1024
    assert abs(i2c_frame_ms(1024) - 23.04) < 0.01
    assert abs(spi_frame_ms(1024) - 0.4096) < 0.001
    # TFT 240x320 RGB565: кадр 153600 байт; SPI 40 МГц ~30,7 мс
    assert frame_bytes(240, 320, 16) == 153600
    assert abs(spi_frame_ms(153600, 40_000_000) - 30.72) < 0.01
    # I2C подтяжка: 3,3 В / 3 мА = 1,1 кОм минимум; 200 пФ -> максимум ~1,77 кОм
    assert abs(i2c_pullup_ohm() - 1100.0) < 1e-6
    assert 1700 < i2c_pullup_max_ohm() < 1850
    # Делитель 10к/20к от 5 В -> 3,33 В, ток 167 мкА
    v, i = level_divider()
    assert abs(v - 3.333) < 0.001 and abs(i - 166.7) < 0.1
    # DS18B20 12 бит -> 750 мс
    assert ds18b20_resolution_ms(12) == 750.0
    print("selftest OK")


if __name__ == "__main__":
    selftest()
    print("EC11 20 PPR x4 =", encoder_cpr(20), "отсчётов/оборот")
    print("Оптический 600 PPR, счёт 100 кГц ->", encoder_rpm_max(2400, 100_000), "об/мин")
    print("Шаговик 1,8 град /16:", stepper_steps_per_rev(), "шагов/оборот")
    print("A4988 Vref при 1 А и R_sense 0,1 Ом:", stepper_vref_a4988(1.0), "В")
    print("OLED 128x64 кадр I2C 400 кГц:", round(i2c_frame_ms(1024), 1), "мс")
    print("TFT 240x320 кадр SPI 40 МГц:", round(spi_frame_ms(153600, 40_000_000), 1), "мс")
