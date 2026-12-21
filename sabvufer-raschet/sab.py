#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Расчёт сабвуферов: закрытый ящик, фазоинвертор, бандпасс.
Для дома и для машины. Параметры динамика - измеренные (см. docs/01).

Запуск:
  python3 sab.py              меню
  python3 sab.py --example    пример на условном 12" динамике
  python3 sab.py --selftest   проверка расчётов
"""

import math
import sys

import sab_calc as sc


def fmt(x, nd=1):
    return "—" if x is None else ("%.*f" % (nd, x))


def show_variants(d, place):
    """Печать вариантов корпусов для одного динамика."""
    car = (place == "car")
    print()
    print("Динамик: Fs=%.1f Гц  Qts=%.3f  Vas=%.1f л  Re=%.1f Ом  Sd=%.0f см2  Xmax=%.1f мм"
          % (d.fs, d.qts, d.vas, d.re, d.sd, d.xmax))
    print(d.verdict())
    print("Место: %s" % ("машина (учтён подъём салона)" if car else "дом"))
    print("-" * 68)

    # Закрытый ящик, две добротности
    for qtc, note in ((0.707, "ровно, домашняя классика"),
                      (0.85, "плотнее/компактнее, лёгкий горб")):
        try:
            r = sc.sealed_box(d, qtc)
        except ValueError as e:
            print("ЗЯ Qtc=%.3f: %s" % (qtc, e))
            continue
        extra = ""
        if car and r["f3"]:
            extra = "  с салоном низ потянется заметно ниже F3"
        print("ЗЯ   Qtc=%.3f  V=%.1f л  Fc=%.1f Гц  F3=%s Гц   (%s)%s"
              % (qtc, r["vb"], r["fc"], fmt(r["f3"]), note, extra))

    # Фазоинвертор, три стиля
    for style, note in (("flat", "ровная АЧХ"),
                        ("deep", "максимум глубины, объём большой"),
                        ("compact", "компактный, глубина в жертву")):
        r = sc.ported_box(d, cabin_gain=car, style=style)
        print("ФИ   %-7s V=%.1f л  Fb=%.1f Гц  F3=%s Гц   (%s)"
              % (style, r["vb"], r["fb"], fmt(r["f3"]), note))
        # порты под этот вариант: диаметры на выбор
        for pd, n in ((7.5, 1), (10.0, 1), (10.0, 2), (12.5, 1)):
            length = sc.port_length_cm(r["vb"], r["fb"], pd, n)
            speed = sc.port_air_speed(d, r["fb"], pd, n)
            warn = ""
            if speed is not None and speed > 17.0:
                warn = "  <-- скорость %.0f м/с, будет свистеть" % speed
            elif speed is not None:
                warn = "  (скорость %.0f м/с)" % speed
            if length < 2.0:
                print("       порт %d x %.1f см: длина %.1f см - слишком короткий, "
                      "брать уже/меньше" % (n, pd, length))
            elif length > 80.0:
                print("       порт %d x %.1f см: длина %.1f см - нереально длинный, "
                      "брать уже или щель вдоль стенки" % (n, pd, length))
            else:
                print("       порт %d x %.1f см: длина %.1f см%s"
                      % (n, pd, length, warn))
        # щелевой порт как вариант: ширина во внутреннюю ширину ящика
        slot_len = sc.slot_port_length_cm(r["vb"], r["fb"], 30.0, 4.0)
        print("       щель 30x4 см: длина %.1f см (настройку проверять измерением)"
              % slot_len)

    # Бандпасс
    r = sc.bandpass_box(d)
    print("Бандпасс 4 пор.: задняя %.1f л + передняя %.1f л = %.1f л, Fb=%.1f Гц, "
          "полоса %s-%s Гц" % (r["vr"], r["vf"], r["vb"], r["fb"],
                               fmt(r["f_lo"], 0), fmt(r["f_hi"], 0)))
    print("  Бандпасс: чувствительность выше, полоса уже, вне полосы искажения")
    print("  не слышно (порт их режет) - перегрузку легко не заметить. Осторожно")
    print("  с мощностью и ходом.")
    print("-" * 68)
    print("Объёмы - ЧИСТЫЕ. К геометрическому объёму ящика прибавить объём")
    print("динамика (~1-3 л), порта и рёбер жёсткости. Наполнитель в ЗЯ")
    print("добавляет кажущиеся 10-20% объёма, в ФИ класть осторожно и не у порта.")
    print("Настройку ФИ проверять по провалу импеданса между пиками (docs/01).")


def ask_float(prompt, default=None):
    while True:
        s = input(prompt).strip().replace(",", ".")
        if not s and default is not None:
            return default
        try:
            return float(s)
        except ValueError:
            print("  нужно число")


def menu_driver():
    print("Параметры динамика (измеренные, методика в docs/01-metodika-sema.md)")
    fs = ask_float("  Fs, Гц: ")
    qts = ask_float("  Qts: ")
    vas = ask_float("  Vas, литры: ")
    re_ = ask_float("  Re, Ом [4]: ", 4.0)
    qes = ask_float("  Qes (0 если не измерена) [0]: ", 0.0)
    sd = ask_float("  Sd, см2 (0 если нет) [0]: ", 0.0)
    xmax = ask_float("  Xmax, мм в одну сторону (0 если нет) [0]: ", 0.0)
    return sc.Driver(fs, qts, vas, re=re_, sd=sd, xmax=xmax, qes=qes)


def menu_ts():
    """Расчёт Тиля-Смолла из сырых измерений."""
    print("Измерение импеданса (генератор + резистор + вольтметр, docs/01)")
    re_ = ask_float("  Re постоянному току, Ом: ")
    fs = ask_float("  Fs - частота максимума импеданса, Гц: ")
    zmax = ask_float("  Zmax на резонансе, Ом: ")
    print("  Уровень для f1/f2: sqrt(Re*Zmax) = %.2f Ом"
          % sc.z_at_q_points(re_, zmax))
    f1 = ask_float("  f1 ниже Fs на этом уровне, Гц: ")
    f2 = ask_float("  f2 выше Fs на этом уровне, Гц: ")
    qms, qes, qts = sc.q_from_impedance(fs, zmax, re_, f1, f2)
    print("  Qms=%.2f  Qes=%.3f  Qts=%.3f" % (qms, qes, qts))
    print("Vas: 1 - добавочная масса, 2 - тестовый ящик")
    how = input("  выбор [1]: ").strip() or "1"
    if how == "2":
        vt = ask_float("  объём тестового ящика чистый, литры: ")
        fc = ask_float("  Fc резонанс в ящике, Гц: ")
        vas = sc.vas_test_box(fs, fc, vt)
        print("  Vas=%.1f л" % vas)
        sd = ask_float("  Sd, см2 (0 если нет) [0]: ", 0.0)
    else:
        d_eff = ask_float("  эффективный диаметр по середине подвеса, см: ")
        sd = sc.sd_from_diameter(d_eff)
        mass = ask_float("  добавочная масса, граммы: ")
        fs_l = ask_float("  резонанс с массой, Гц: ")
        vas, mms, cms = sc.vas_added_mass(fs, fs_l, mass, sd)
        print("  Sd=%.0f см2  Mms=%.1f г  Cms=%.3f мм/Н  Vas=%.1f л"
              % (sd, mms, cms, vas))
    xmax = ask_float("  Xmax, мм (0 если нет) [0]: ", 0.0)
    return sc.Driver(fs, qts, vas, re=re_, sd=sd, xmax=xmax, qms=qms, qes=qes)


def selftest():
    ok = []

    def check(name, cond):
        ok.append(cond)
        print("%s %s" % ("OK  " if cond else "FAIL", name))

    # ЗЯ: Fs30 Qts0.4 Vas50, Qtc0.707 -> V=50/((0.707/0.4)^2-1)=23.5 л, Fc=53.0
    d = sc.Driver(30, 0.4, 50, re=3.6, sd=510, xmax=12, qes=0.44)
    r = sc.sealed_box(d, 0.707)
    check("ЗЯ объём 23.5 л", abs(r["vb"] - 23.5) < 0.3)
    check("ЗЯ Fc 53 Гц", abs(r["fc"] - 53.0) < 0.5)
    check("ЗЯ АЧХ на Fc около -3 дБ при Qtc=0.707",
          abs(sc.sealed_response_db(d, r["vb"], r["fc"]) + 3.0) < 0.3)

    # Q из импеданса: синтетика Re4 Zmax40 Fs30 f1/f2 симметрично
    qms, qes, qts = sc.q_from_impedance(30, 40, 4.0, 25.0, 36.0)
    check("Qms по импедансу", abs(qms - 30 / 11 * math.sqrt(10)) < 0.01)
    check("Qts = Qms*Qes/(Qms+Qes)", abs(qts - qms * qes / (qms + qes)) < 1e-9)

    # Vas добавочной массой: обратный ход. Mms=100г, Fs30 -> Cms, Vas при Sd510
    vas, mms, cms = sc.vas_added_mass(30, 30 / math.sqrt(2), 100.0, 510)
    check("Mms из добавочной массы 100 г", abs(mms - 100.0) < 0.5)
    check("Vas правдоподобен (80-130 л)", 80 < vas < 130)

    # Vas тестовым ящиком: Vas50, Vtest25 -> Fc=Fs*sqrt(3)
    vas2 = sc.vas_test_box(30, 30 * math.sqrt(3), 25)
    check("Vas тестовым ящиком 50 л", abs(vas2 - 50) < 0.1)

    # Порт: длина -> настройка обратно
    length = sc.port_length_cm(50, 32, 10.0, 1)
    fb_back = sc.port_tuning_hz(50, 10.0, length, 1)
    check("порт: длина/настройка сходятся", abs(fb_back - 32) < 0.05)
    check("порт 50л/32Гц/10см длина 30-45 см", 30 < length < 45)

    # ФИ подбор: объём и настройка в разумных пределах, F3 ниже ЗЯ
    rp = sc.ported_box(d, style="flat")
    check("ФИ объём 15-100 л", 15 < rp["vb"] < 100)
    check("ФИ Fb 20-45 Гц", 20 < rp["fb"] < 45)
    check("ФИ F3 ниже, чем у ЗЯ", rp["f3"] < r["f3"])
    rd = sc.ported_box(d, style="deep")
    check("ФИ deep не мельче flat по F3", rd["f3"] <= rp["f3"] + 1.0)
    rc = sc.ported_box(d, cabin_gain=True, style="flat")
    check("ФИ для машины не глубже домашнего по F3 (салон добавит)",
          rc["f3"] >= rp["f3"] - 1.0)

    # Бандпасс
    rb = sc.bandpass_box(d)
    check("бандпасс объёмы положительные", rb["vr"] > 0 and rb["vf"] > 0)
    check("бандпасс полоса задана", rb["f_lo"] is not None and rb["f_hi"] is not None
          and rb["f_hi"] > rb["f_lo"])

    # Скорость в порте: узкий порт быстрее широкого
    v_narrow = sc.port_air_speed(d, 32, 7.5, 1)
    v_wide = sc.port_air_speed(d, 32, 12.5, 1)
    check("скорость в узком порте выше", v_narrow > v_wide > 0)

    print("Итого: %d/%d" % (sum(ok), len(ok)))
    return 0 if all(ok) else 1


def main(argv):
    if "--selftest" in argv:
        return selftest()
    if "--example" in argv:
        d = sc.Driver(28, 0.42, 65, re=3.6, sd=510, xmax=14, qes=0.46,
                      name="условный 12 дюймов")
        print("ПРИМЕР: условный 12\" динамик, цифры выдуманные для показа")
        show_variants(d, "home")
        show_variants(d, "car")
        return 0
    print("Расчёт сабвуферов. Методика измерения динамика: docs/01-metodika-sema.md")
    print("1 - ввести Fs/Qts/Vas готовыми")
    print("2 - посчитать Тиля-Смолла из измерений импеданса")
    choice = input("выбор [1]: ").strip() or "1"
    d = menu_ts() if choice == "2" else menu_driver()
    place = input("Куда: 1 - дом, 2 - машина [1]: ").strip() or "1"
    show_variants(d, "car" if place == "2" else "home")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
