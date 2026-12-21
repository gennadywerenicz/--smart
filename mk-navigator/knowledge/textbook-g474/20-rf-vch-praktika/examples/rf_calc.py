#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Калькулятор RF-практика: дБм, КСВ, FSPL, бюджет линка, Френель, шум.

Идея: Геннадий Веренич · Реализация: Muse.
Запуск самопроверки: python3 rf_calc.py
Цифры самопроверки сверены с примерами модуля 20-rf-vch-praktika.
"""
import math

C = 299_792_458.0  # скорость света, м/с


def dbm_from_mw(mw):
    return 10 * math.log10(mw)


def mw_from_dbm(dbm):
    return 10 ** (dbm / 10)


def vrms_50ohm(dbm):
    """RMS-напряжение мощности dbm на нагрузке 50 Ом, вольты."""
    return math.sqrt(mw_from_dbm(dbm) / 1000 * 50)


def gamma_from_vswr(vswr):
    return (vswr - 1) / (vswr + 1)


def vswr_from_gamma(gamma):
    return (1 + abs(gamma)) / (1 - abs(gamma))


def mismatch_loss_db(vswr):
    g = gamma_from_vswr(vswr)
    return -10 * math.log10(1 - g * g)


def return_loss_db(vswr):
    return -20 * math.log10(gamma_from_vswr(vswr))


def wavelength_m(freq_hz):
    return C / freq_hz


def fspl_db(freq_mhz, dist_km):
    """Потери свободного пространства, дБ."""
    return 32.44 + 20 * math.log10(freq_mhz) + 20 * math.log10(dist_km)


def fresnel_radius_m(freq_hz, dist_m):
    """Радиус первой зоны Френеля в середине трассы, метры."""
    return 0.5 * math.sqrt(wavelength_m(freq_hz) * dist_m)


def noise_floor_dbm(bandwidth_hz, nf_db=0.0):
    return -174 + 10 * math.log10(bandwidth_hz) + nf_db


def link_budget_dbm(tx_dbm, tx_ant_dbi, rx_ant_dbi,
                    cable_loss_db, freq_mhz, dist_km, extra_loss_db=0.0):
    """Принятая мощность, дБм. cable_loss_db — суммарно оба конца."""
    return (tx_dbm + tx_ant_dbi + rx_ant_dbi - cable_loss_db
            - fspl_db(freq_mhz, dist_km) - extra_loss_db)


def eirp_dbm(tx_dbm, cable_loss_db, ant_dbi):
    return tx_dbm - cable_loss_db + ant_dbi


def _close(a, b, tol=0.15):
    assert abs(a - b) <= tol, (a, b)


def selftest():
    _close(dbm_from_mw(100), 20)
    _close(mw_from_dbm(14), 25.1, 0.2)
    _close(vrms_50ohm(0), 0.224, 0.01)
    _close(vrms_50ohm(-100) * 1e6, 2.24, 0.1)
    # Таблица КСВ из 01-db-ksv-soglasovanie.md
    _close(mismatch_loss_db(1.5), 0.18, 0.05)
    _close(mismatch_loss_db(2.0), 0.51, 0.05)
    _close(mismatch_loss_db(3.0), 1.25, 0.05)
    _close(return_loss_db(1.5), 14.0, 0.2)
    _close(vswr_from_gamma(gamma_from_vswr(2.0)), 2.0, 0.01)
    # Длины волн
    _close(wavelength_m(868e6), 0.345, 0.01)
    _close(wavelength_m(2.4e9) / 4 * 100, 3.1, 0.1)
    # FSPL из 03-byudzhet-radiolinka-moduli.md
    _close(fspl_db(868, 1), 91.2)
    _close(fspl_db(868, 10), 111.2)
    _close(fspl_db(2400, 0.1), 80.0)
    _close(fspl_db(2400, 1), 100.0)
    # Френель на 1 км
    _close(fresnel_radius_m(868e6, 1000), 9.3, 0.2)
    _close(fresnel_radius_m(2.4e9, 1000), 5.6, 0.2)
    # Шум
    _close(noise_floor_dbm(125e3), -123.0, 0.2)
    _close(noise_floor_dbm(20e6), -101.0, 0.2)
    # Примеры линка: LoRa 10 км и Wi-Fi 100 м / 1 км
    _close(link_budget_dbm(14, 2, 2, 2, 868, 10), -95.2)
    _close(link_budget_dbm(20, 2, 2, 0, 2400, 0.1), -56.0)
    _close(link_budget_dbm(20, 2, 2, 0, 2400, 1), -76.0)
    _close(eirp_dbm(14, 1, 2), 15)
    print("rf_calc selftest OK")
    print(f"LoRa 868 МГц 10 км: принято {link_budget_dbm(14,2,2,2,868,10):.1f} дБм, "
          f"запас к -137 дБм: {link_budget_dbm(14,2,2,2,868,10)+137:.1f} дБ")
    print(f"Wi-Fi 2,4 ГГц 100 м: принято {link_budget_dbm(20,2,2,0,2400,0.1):.1f} дБм")


if __name__ == "__main__":
    selftest()
