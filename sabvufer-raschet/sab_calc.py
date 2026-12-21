#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Ядро расчёта сабвуферов. Чистый Python, без зависимостей.

Что считает:
  * параметры Тиля-Смолла по измерению импеданса (Fs, Zmax, f1, f2, Re);
  * Vas методом добавочной массы и методом тестового ящика;
  * закрытый ящик (ЗЯ) под заданную Qtc;
  * фазоинвертор (ФИ): подбор объёма и настройки численным поиском по
    амплитудной характеристике, размеры круглого и щелевого порта;
  * бандпасс 4-го порядка: подбор объёмов и настройки поиском;
  * АЧХ в дБ для ЗЯ и ФИ, оценку F3, скорость воздуха в порте.

Честные границы: модель линейная, на малых сигналах. Реальный динамик на
большой громкости уходит из параметров (подвес, катушка греется), комната
и салон машины добавляют своё. Поэтому расчёт - стартовая точка, настройку
порта и объёма проверяют измерением импеданса готового ящика (см. docs/).
"""

import math

C_SOUND = 343.0      # скорость звука, м/с (20 C)
RHO_AIR = 1.18       # плотность воздуха, кг/м3


# ---------------------------------------------------------------- динамик

class Driver:
    """Параметры Тиля-Смолла одного динамика.

    fs  - резонанс в свободном воздухе, Гц
    qts - полная добротность
    vas - эквивалентный объём, литры
    re  - сопротивление катушки постоянному току, Ом
    sd  - эффективная площадь диффузора, см2 (необязательно)
    xmax- линейный ход в одну сторону, мм (необязательно)
    qms, qes - механическая и электрическая добротности (необязательно)
    """

    def __init__(self, fs, qts, vas, re=0.0, sd=0.0, xmax=0.0,
                 qms=0.0, qes=0.0, name=""):
        if fs <= 0 or qts <= 0 or vas <= 0:
            raise ValueError("Fs, Qts и Vas должны быть больше нуля")
        self.fs = float(fs)
        self.qts = float(qts)
        self.vas = float(vas)
        self.re = float(re)
        self.sd = float(sd)
        self.xmax = float(xmax)
        self.qms = float(qms)
        self.qes = float(qes)
        self.name = name

    @property
    def ebp(self):
        """EBP = Fs/Qes: >100 тяготеет к ФИ, <50 к ЗЯ, между - оба варианта."""
        if self.qes > 0:
            return self.fs / self.qes
        return self.fs / self.qts  # грубая оценка, если Qes не измерена

    def verdict(self):
        e = self.ebp
        if e >= 100:
            return "EBP=%.0f: динамик тяготеет к фазоинвертору" % e
        if e <= 50:
            return "EBP=%.0f: динамик тяготеет к закрытому ящику" % e
        return "EBP=%.0f: подходят и ЗЯ, и ФИ - сравнивать по месту и вкусу" % e


def q_from_impedance(fs, zmax, re, f1, f2):
    """Qms/Qes/Qts по кривой импеданса в свободном воздухе.

    fs   - частота максимума импеданса, Гц
    zmax - импеданс на резонансе, Ом
    re   - сопротивление постоянному току, Ом
    f1,f2- частоты ниже и выше fs, где импеданс равен sqrt(re*zmax), Ом->Гц
    Возвращает (qms, qes, qts).
    """
    if not (0 < f1 < fs < f2):
        raise ValueError("нужно f1 < Fs < f2")
    if zmax <= re or re <= 0:
        raise ValueError("нужно Zmax > Re > 0")
    r0 = zmax / re
    qms = fs / (f2 - f1) * math.sqrt(r0)
    qes = qms / (r0 - 1.0)
    qts = qms * qes / (qms + qes)
    return qms, qes, qts


def z_at_q_points(re, zmax):
    """Уровень импеданса, на котором ищут f1 и f2: sqrt(Re*Zmax)."""
    return math.sqrt(re * zmax)


def vas_added_mass(fs, fs_loaded, added_mass_g, sd_cm2):
    """Vas методом добавочной массы.

    fs         - резонанс без массы, Гц
    fs_loaded  - резонанс с массой на диффузоре, Гц (ниже fs)
    added_mass_g - добавочная масса, граммы (пластилин/монеты, взвесить)
    sd_cm2     - эффективная площадь диффузора, см2
    Возвращает (vas_litres, mms_g, cms_mm_per_n).
    """
    if not (0 < fs_loaded < fs):
        raise ValueError("резонанс с массой должен быть ниже, чем без массы")
    if added_mass_g <= 0 or sd_cm2 <= 0:
        raise ValueError("масса и Sd должны быть больше нуля")
    mms_g = added_mass_g / ((fs / fs_loaded) ** 2 - 1.0)
    mms = mms_g / 1000.0                      # кг
    cms = 1.0 / ((2.0 * math.pi * fs) ** 2 * mms)   # м/Н
    sd = sd_cm2 * 1e-4                        # м2
    vas_m3 = RHO_AIR * C_SOUND ** 2 * sd ** 2 * cms
    return vas_m3 * 1000.0, mms_g, cms * 1000.0


def vas_test_box(fs, fc, vtest_litres):
    """Vas методом тестового закрытого ящика известного объёма.

    fc - резонанс динамика в тестовом ящике, Гц (выше fs).
    """
    if not (fc > fs > 0) or vtest_litres <= 0:
        raise ValueError("нужно Fc > Fs и объём ящика больше нуля")
    return vtest_litres * ((fc / fs) ** 2 - 1.0)


def sd_from_diameter(d_eff_cm):
    """Sd по эффективному диаметру: меряют по середине подвеса, см -> см2."""
    if d_eff_cm <= 0:
        raise ValueError("диаметр должен быть больше нуля")
    return math.pi * (d_eff_cm / 2.0) ** 2


# ------------------------------------------------------------------- АЧХ

def sealed_response_db(driver, vb_litres, freq):
    """АЧХ закрытого ящика, дБ относительно полки. 2-й порядок."""
    if vb_litres <= 0 or freq <= 0:
        raise ValueError("объём и частота больше нуля")
    alpha = driver.vas / vb_litres
    fc = driver.fs * math.sqrt(1.0 + alpha)
    qtc = driver.qts * math.sqrt(1.0 + alpha)
    x = freq / fc
    # |H| = x^2 / sqrt((1-x^2)^2 + (x/Qtc)^2)
    mag = x * x / math.sqrt((1.0 - x * x) ** 2 + (x / qtc) ** 2)
    return 20.0 * math.log10(mag) if mag > 0 else -999.0


def ported_response_db(driver, vb_litres, fb, freq, ql=7.0):
    """АЧХ фазоинвертора, дБ относительно полки. Модель Смолла, 4-й порядок.

    ql - добротность потерь ящика/порта; 7 - обычное значение, 15 - почти
    без потерь, 3-5 - щели, неплотности, много наполнителя у порта.
    """
    if vb_litres <= 0 or fb <= 0 or freq <= 0:
        raise ValueError("объём, настройка и частота больше нуля")
    g = freq / driver.fs          # нормированная частота
    h = fb / driver.fs            # нормированная настройка
    alpha = driver.vas / vb_litres
    qt = driver.qts
    # D(s), s = j*g:
    # s^4 + a3 s^3 + a2 s^2 + a1 s + a0, числитель s^4
    a3 = 1.0 / qt + h / ql
    a2 = 1.0 + alpha + h * h + h / (qt * ql)
    a1 = h * h / qt + h / ql
    a0 = h * h
    # s=jg: s^2=-g^2, s^3=-j g^3, s^4=g^4
    re_part = g ** 4 - a2 * g * g + a0
    im_part = -a3 * g ** 3 + a1 * g
    den = math.hypot(re_part, im_part)
    mag = g ** 4 / den if den > 0 else 0.0
    return 20.0 * math.log10(mag) if mag > 0 else -999.0


def find_f3(response_fn, f_lo=10.0, f_hi=200.0):
    """Частота, где АЧХ падает до -3 дБ (ищем сверху вниз от полки)."""
    # идём от высокой частоты вниз, ищем первое пересечение -3 дБ
    prev_f, prev_db = f_hi, response_fn(f_hi)
    f = f_hi
    while f > f_lo:
        f *= 0.98
        db = response_fn(f)
        if prev_db >= -3.0 >= db:
            # линейная интерполяция по log f
            t = (-3.0 - prev_db) / (db - prev_db) if db != prev_db else 0.0
            return math.exp(math.log(prev_f) + t * (math.log(f) - math.log(prev_f)))
        prev_f, prev_db = f, db
    return None


# ---------------------------------------------------------- закрытый ящик

def sealed_box(driver, qtc_target=0.707):
    """ЗЯ под целевую Qtc. Возвращает словарь с объёмом, Fc и F3."""
    if qtc_target <= driver.qts:
        raise ValueError(
            "Qtc=%.3f недостижима: она не может быть ниже Qts=%.3f динамика "
            "даже в бесконечном ящике" % (qtc_target, driver.qts))
    vb = driver.vas / ((qtc_target / driver.qts) ** 2 - 1.0)
    fc = driver.fs * qtc_target / driver.qts
    f3 = find_f3(lambda f: sealed_response_db(driver, vb, f))
    return {"type": "sealed", "vb": vb, "fc": fc, "qtc": qtc_target, "f3": f3}


def sealed_by_volume(driver, vb_litres):
    """ЗЯ заданного объёма: какая получится Qtc, Fc, F3."""
    alpha = driver.vas / vb_litres
    qtc = driver.qts * math.sqrt(1.0 + alpha)
    fc = driver.fs * math.sqrt(1.0 + alpha)
    f3 = find_f3(lambda f: sealed_response_db(driver, vb_litres, f))
    return {"type": "sealed", "vb": vb_litres, "fc": fc, "qtc": qtc, "f3": f3}


# ---------------------------------------------------------- фазоинвертор

def port_length_cm(vb_litres, fb, port_diam_cm, n_ports=1):
    """Длина круглого порта, см. Формула Гельмгольца с концевой поправкой.

    Поправка 0.732*d на оба конца суммарно - приближение для порта, один
    конец которого в стенке. Реальную настройку проверяют по провалу
    импеданса между двумя пиками и подрезают/удлиняют порт.
    """
    if vb_litres <= 0 or fb <= 0 or port_diam_cm <= 0 or n_ports < 1:
        raise ValueError("объём, настройка, диаметр и число портов больше нуля")
    vb = vb_litres / 1000.0                       # м3
    sp = n_ports * math.pi * (port_diam_cm / 200.0) ** 2   # м2, суммарно
    # Fb = c/(2pi) * sqrt(Sp/(Vb*Leff))  ->  Leff = Sp/(Vb*(2pi Fb/c)^2)
    leff = sp / (vb * (2.0 * math.pi * fb / C_SOUND) ** 2)
    length = leff - 0.732 * (port_diam_cm / 100.0)
    return length * 100.0


def port_tuning_hz(vb_litres, port_diam_cm, length_cm, n_ports=1):
    """Обратная задача: настройка по готовому порту (проверка формулы)."""
    vb = vb_litres / 1000.0
    sp = n_ports * math.pi * (port_diam_cm / 200.0) ** 2
    leff = length_cm / 100.0 + 0.732 * (port_diam_cm / 100.0)
    return C_SOUND / (2.0 * math.pi) * math.sqrt(sp / (vb * leff))


def slot_port_length_cm(vb_litres, fb, width_cm, height_cm):
    """Длина щелевого порта по площади. Поправка грубее, чем у круглого:
    эквивалентный диаметр по площади, настройку обязательно проверять."""
    area_cm2 = width_cm * height_cm
    d_eq = 2.0 * math.sqrt(area_cm2 / math.pi)
    return port_length_cm(vb_litres, fb, d_eq, 1)


def port_air_speed(driver, fb, port_diam_cm, n_ports=1):
    """Оценка пиковой скорости воздуха в порте на настройке, м/с.

    Объёмная скорость порта на Fb порядка 2*pi*Fb*Sd*Xmax (диффузор на
    пределе хода). Выше ~17 м/с слышны свист и хрип порта, выше 25 - плохо.
    Нужны Sd и Xmax; без них возвращает None.
    """
    if driver.sd <= 0 or driver.xmax <= 0:
        return None
    vd = driver.sd * 1e-4 * driver.xmax / 1000.0       # м3, вытесняемый объём
    sp = n_ports * math.pi * (port_diam_cm / 200.0) ** 2
    return 2.0 * math.pi * fb * vd / sp


def _ported_score(driver, vb, fb, target_db_fn, f3_weight):
    """Оценка варианта ФИ: отклонение АЧХ от цели в полосе + цена за F3."""
    err = 0.0
    n = 0
    f = 20.0
    while f <= 120.0:
        db = ported_response_db(driver, vb, fb, f)
        tgt = target_db_fn(f)
        # горб выше цели штрафуем сильнее провала: горб слышнее.
        # Провал глубоко внизу (ниже 32 Гц) штрафуем слабо: требовать
        # ровную полку до 20 Гц - значит раздуть ящик до безобразия,
        # глубину отдельно учитывает цена за F3.
        d = db - tgt
        w = 1.6 if d > 0 else (0.25 if f < 32.0 else 1.0)
        err += (d * d) * w
        n += 1
        f *= 1.12
    f3 = find_f3(lambda x: ported_response_db(driver, vb, fb, x))
    if f3 is None:
        f3 = 200.0
    return err / n + f3_weight * max(0.0, f3 - 25.0), f3


def ported_box(driver, vb_max=None, cabin_gain=False, style="flat"):
    """Подбор ФИ поиском по объёму и настройке.

    style: "flat"   - ровная АЧХ, разумный объём;
           "deep"   - максимум глубины, объём не жалеем;
           "compact"- минимальный объём при приличной АЧХ (vb_max обязателен
                      или берётся 0.6*Vas).
    cabin_gain: True для машины - цель АЧХ с наклоном вниз, салон добавит
    примерно +12 дБ/окт ниже ~50 Гц (грубая модель, зависит от салона).
    """
    if cabin_gain:
        def target(f):
            return -12.0 * math.log2(50.0 / f) if f < 50.0 else 0.0
    else:
        def target(f):
            return 0.0

    # Диапазоны поиска - вокруг классических выравниваний Смолла, иначе
    # оптимизатор уходит в крайности: огромный ящик с настройкой в инфразвук
    # или крошечный с портом длиной в метр.
    if style == "deep":
        vb_lo, vb_hi, f3_w = 0.7 * driver.vas, 2.2 * driver.vas, 0.30
        fb_lo, fb_hi = 0.72 * driver.fs, 1.05 * driver.fs
    elif style == "compact":
        vb_hi = vb_max if vb_max else 0.65 * driver.vas
        vb_lo, f3_w = 0.25 * driver.vas, 0.03
        fb_lo, fb_hi = 0.85 * driver.fs, 1.30 * driver.fs
    else:  # flat
        vb_lo, vb_hi, f3_w = 0.4 * driver.vas, 1.5 * driver.vas, 0.10
        fb_lo, fb_hi = 0.80 * driver.fs, 1.20 * driver.fs
    if cabin_gain:
        # в машине салон добавит низ: настройку не уводим вниз (иначе в
        # маленьком объёме порт получается метровой длины), объём меньше
        fb_lo = max(fb_lo, 1.05 * driver.fs)
        fb_hi = max(fb_hi, 1.40 * driver.fs)
        vb_lo = max(vb_lo, 0.4 * driver.vas)
        vb_hi = min(vb_hi, 1.1 * driver.vas)
    if vb_max:
        vb_hi = min(vb_hi, vb_max)

    best = None
    vb = vb_lo
    while vb <= vb_hi * 1.001:
        fb = fb_lo
        while fb <= fb_hi:
            score, f3 = _ported_score(driver, vb, fb, target, f3_w)
            if style == "compact":
                score += 0.004 * vb          # компактность тоже в цене
            elif style == "flat":
                score += 0.003 * vb          # объём не бесплатный
            if best is None or score < best[0]:
                best = (score, vb, fb, f3)
            fb *= 1.03
        vb *= 1.06
    _, vb, fb, f3 = best
    return {"type": "ported", "vb": vb, "fb": fb, "f3": f3, "style": style}


# --------------------------------------------------------------- бандпасс

def bandpass_response_db(driver, vr_litres, vf_litres, fb, freq, ql=7.0):
    """АЧХ бандпасса 4-го порядка (ЗЯ сзади, ФИ спереди), дБ от пика полосы.

    Модель: задняя камера даёт жёсткость, передняя с портом - резонанс.
    Считаем через эквивалентную схему малых сигналов численным решением
    узловых уравнений объёмов; нормировка - по максимуму в полосе делает
    вызывающий код, здесь уровень относительный.
    """
    # Нормированные величины (метод Смолла для бандпасса):
    # alpha_r = Vas/Vr, alpha_f = Vas/Vf, h = Fb/Fs, g = f/Fs
    ar = driver.vas / vr_litres
    af = driver.vas / vf_litres
    h = fb / driver.fs
    g = freq / driver.fs
    qt = driver.qts
    # Полином знаменателя 4-го порядка, числитель ~ s^2 (полоса пропускания):
    a3 = 1.0 / qt + h / ql
    a2 = 1.0 + ar + af + h * h + h / (qt * ql)
    a1 = (h * h) / qt + h * (1.0 + ar) / ql
    a0 = h * h * (1.0 + ar)
    re_part = g ** 4 - a2 * g * g + a0
    im_part = -a3 * g ** 3 + a1 * g
    den = math.hypot(re_part, im_part)
    mag = (g * g) / den if den > 0 else 0.0
    return 20.0 * math.log10(mag) if mag > 0 else -999.0


def bandpass_box(driver, style="flat"):
    """Подбор бандпасса поиском: объёмы камер и настройка порта.

    Цель - полоса примерно 30-90 Гц без большого горба. Бандпасс даёт
    чувствительность ценой узкой полосы и нелинейности вне её; для дома
    обычно хуже ФИ, в машине при нехватке места иногда выручает.
    """
    best = None
    vr = 0.2 * driver.vas
    while vr <= 1.6 * driver.vas:
        vf = 0.15 * driver.vas
        while vf <= 1.2 * driver.vas:
            fb = 0.9 * driver.fs
            while fb <= 2.2 * driver.fs:
                # АЧХ и её пик
                pts = []
                f = 18.0
                while f <= 160.0:
                    pts.append((f, bandpass_response_db(driver, vr, vf, fb, f)))
                    f *= 1.1
                peak = max(db for _, db in pts)
                err = 0.0
                for f, db in pts:
                    rel = db - peak
                    if 32.0 <= f <= 85.0:
                        err += rel * rel          # в полосе хотим ровно
                    elif f > 110.0:
                        err += 0.3 * max(0.0, rel + 12.0) ** 2  # выше - спад
                score = err + (0.002 * (vr + vf) if style == "compact" else 0.0)
                if best is None or score < best[0]:
                    best = (score, vr, vf, fb, peak)
                fb *= 1.05
            vf *= 1.15
        vr *= 1.15
    _, vr, vf, fb, peak = best
    # границы полосы по -3 дБ от пика
    lo = hi = None
    f = 15.0
    prev = bandpass_response_db(driver, vr, vf, fb, f) - peak
    while f <= 250.0:
        nf = f * 1.03
        db = bandpass_response_db(driver, vr, vf, fb, nf) - peak
        if lo is None and prev < -3.0 <= db:
            lo = nf
        if lo is not None and prev >= -3.0 > db:
            hi = nf
            break
        f, prev = nf, db
    return {"type": "bandpass", "vr": vr, "vf": vf, "fb": fb,
            "f_lo": lo, "f_hi": hi, "vb": vr + vf}


# ----------------------------------------------------------------- прочее

def cabin_gain_db(freq, corner_hz=50.0):
    """Грубая модель подъёма салона: +12 дБ/окт ниже corner_hz."""
    if freq >= corner_hz:
        return 0.0
    return 12.0 * math.log2(corner_hz / freq)


def net_volume_litres(gross_litres, driver_litres=2.0, port_litres=0.0,
                      bracing_litres=0.5):
    """Чистый объём: из геометрического вычитаем динамик, порт, рёбра."""
    return gross_litres - driver_litres - port_litres - bracing_litres


def box_dims_for_volume(vb_litres, ratio=(1.0, 1.4, 0.75), wall_mm=18.0):
    """Внутренние размеры (см) под объём и пропорции сторон.

    ratio - пропорции ширина:высота:глубина. Избегать равных сторон и
    кратных размеров: стоячие волны внутри ящика.
    """
    v_cm3 = vb_litres * 1000.0
    k = (v_cm3 / (ratio[0] * ratio[1] * ratio[2])) ** (1.0 / 3.0)
    return tuple(r * k for r in ratio)
