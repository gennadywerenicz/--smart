#!/usr/bin/env python3
# Тесты ядра расчёта. Запуск: python3 tests/test_sab.py  (или --selftest у sab.py)
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import sab_calc as sc


def main():
    d = sc.Driver(30, 0.4, 50, re=3.6, sd=510, xmax=12, qes=0.44)

    # ЗЯ
    r = sc.sealed_box(d, 0.707)
    assert abs(r["vb"] - 23.5) < 0.3, r
    assert abs(r["fc"] - 53.0) < 0.5, r
    try:
        sc.sealed_box(sc.Driver(30, 0.8, 50), 0.707)
        raise AssertionError("Qtc ниже Qts должна быть ошибкой")
    except ValueError:
        pass

    # Добротности из импеданса
    qms, qes, qts = sc.q_from_impedance(30, 40, 4.0, 25.0, 36.0)
    assert abs(qts - qms * qes / (qms + qes)) < 1e-9
    assert 0 < qts < qes < qms

    # Vas двумя способами, обратные задачи
    vas, mms, _ = sc.vas_added_mass(30, 30 / math.sqrt(2), 100.0, 510)
    assert abs(mms - 100.0) < 0.5 and 80 < vas < 130
    assert abs(sc.vas_test_box(30, 30 * math.sqrt(3), 25) - 50) < 0.1

    # Порт туда-обратно
    length = sc.port_length_cm(50, 32, 10.0, 1)
    assert abs(sc.port_tuning_hz(50, 10.0, length, 1) - 32) < 0.05
    # два порта той же площади, что один широкий: длина близкая
    l2 = sc.port_length_cm(50, 32, 7.07, 2)
    assert abs(l2 - length) < 3.0

    # ФИ: глубже ЗЯ, машина не глубже дома
    rp = sc.ported_box(d, style="flat")
    assert rp["f3"] < r["f3"]
    rc = sc.ported_box(d, cabin_gain=True, style="flat")
    assert rc["f3"] >= rp["f3"] - 1.0
    rcomp = sc.ported_box(d, style="compact")
    assert rcomp["vb"] <= 0.65 * d.vas + 1.0

    # АЧХ ФИ на полке около 0 дБ, далеко ниже настройки сильно вниз
    assert abs(sc.ported_response_db(d, rp["vb"], rp["fb"], 150) ) < 1.0
    assert sc.ported_response_db(d, rp["vb"], rp["fb"], 12) < -20

    # Бандпасс
    rb = sc.bandpass_box(d)
    assert rb["vr"] > 0 and rb["vf"] > 0 and rb["f_hi"] > rb["f_lo"]

    # Скорость в порте и подъём салона
    assert sc.port_air_speed(d, 32, 7.5) > sc.port_air_speed(d, 32, 12.5) > 0
    assert sc.cabin_gain_db(25) == 12.0 and sc.cabin_gain_db(60) == 0.0

    print("OK: все тесты пройдены")
    return 0


if __name__ == "__main__":
    sys.exit(main())
