#!/usr/bin/env python3
"""DSP-кирпичи: FFT radix-2, окна, пик, FIR, биквад RBJ, Гёрцель, Q15.

Модуль 43, файлы 01/02/03/06. Чистый Python stdlib (cmath/math),
чтобы сверять с CMSIS-DSP и своими сигналами без numpy.
    python3 dsp.py --selftest
"""
import cmath
import math
import sys


def fft(x):
    """Итеративный FFT radix-2. Длина -- степень двойки.

    В изделие на МК -- CMSIS-DSP arm_rfft_fast_f32 (файл 01);
    здесь эталон для проверки и учёбы.
    """
    n = len(x)
    if n == 0 or n & (n - 1):
        raise ValueError("length must be power of two")
    a = [complex(v) for v in x]
    # Бит-реверс перестановка.
    j = 0
    for i in range(1, n):
        bit = n >> 1
        while j & bit:
            j ^= bit
            bit >>= 1
        j |= bit
        if i < j:
            a[i], a[j] = a[j], a[i]
    length = 2
    while length <= n:
        ang = -2j * math.pi / length
        wlen = cmath.exp(ang)
        for i in range(0, n, length):
            w = 1 + 0j
            half = length // 2
            for k in range(half):
                u = a[i + k]
                v = a[i + k + half] * w
                a[i + k] = u + v
                a[i + k + half] = u - v
                w *= wlen
        length *= 2
    return a


def window(name, n):
    """Окна: rect/hann/hamming/blackman. Возвращает (коэффициенты, coherent gain)."""
    if name == "rect":
        w = [1.0] * n
    elif name == "hann":
        w = [0.5 - 0.5 * math.cos(2 * math.pi * i / (n - 1)) for i in range(n)]
    elif name == "hamming":
        w = [0.54 - 0.46 * math.cos(2 * math.pi * i / (n - 1)) for i in range(n)]
    elif name == "blackman":
        w = [0.42 - 0.5 * math.cos(2 * math.pi * i / (n - 1))
             + 0.08 * math.cos(4 * math.pi * i / (n - 1)) for i in range(n)]
    else:
        raise ValueError(f"unknown window {name!r}")
    return w, sum(w) / n


def spectrum_amplitudes(x, win="hann"):
    """Односторонний спектр амплитуд: список длиной N/2+1.

    Амплитуда синуса, попавшего в бин, возвращается с поправкой окна:
    A = 2*|X[k]| / (N * coherent_gain), для DC и Найквиста без двойки.
    """
    n = len(x)
    w, gain = window(win, n)
    spec = fft([x[i] * w[i] for i in range(n)])
    out = []
    for k in range(n // 2 + 1):
        mag = abs(spec[k]) / (n * gain)
        out.append(mag if k in (0, n // 2) else 2 * mag)
    return out


def peak_frequency(x, fs, win="hann"):
    """Частота и амплитуда главного пика с параболической интерполяцией.

    Интерполяция по логарифму модуля трёх бинов вокруг максимума.
    Возвращает (частота_Гц, амплитуда_оценка).
    """
    amps = spectrum_amplitudes(x, win)
    k = max(range(1, len(amps) - 1), key=lambda i: amps[i])
    a, b, c = (math.log(max(amps[k - 1], 1e-12)),
               math.log(max(amps[k], 1e-12)),
               math.log(max(amps[k + 1], 1e-12)))
    denom = a - 2 * b + c
    delta = 0.5 * (a - c) / denom if denom != 0 else 0.0
    freq = (k + delta) * fs / len(x)
    amp = amps[k] * math.exp(-0.25 * (a - c) * delta) if denom != 0 else amps[k]
    return freq, amp


def fir_lowpass(cutoff_hz, fs, num_taps, win="hann"):
    """FIR ФНЧ проектированием окном. num_taps нечётное -- симметрия."""
    if num_taps % 2 == 0:
        raise ValueError("num_taps must be odd")
    fc = cutoff_hz / fs  # нормированная частота, циклов/отсчёт
    mid = (num_taps - 1) / 2
    w, _ = window(win, num_taps)
    h = []
    for i in range(num_taps):
        m = i - mid
        sinc = 2 * fc if m == 0 else math.sin(2 * math.pi * fc * m) / (math.pi * m)
        h.append(sinc * w[i])
    s = sum(h)
    return [v / s for v in h]  # усиление 1 на DC


def fir_apply(x, h):
    """Прямая свёртка; выход той же длины, края -- с нулевой историей."""
    out = []
    for n in range(len(x)):
        acc = 0.0
        for k, hk in enumerate(h):
            if n - k >= 0:
                acc += hk * x[n - k]
        out.append(acc)
    return out


def biquad_rbj(kind, f0, fs, q=0.7071, gain_db=0.0):
    """Коэффициенты биквада по RBJ Audio EQ Cookbook.

    kind: lowpass/highpass/notch/peaking. Возвращает (b0,b1,b2,a1,a2)
    для y = b0 x + b1 x1 + b2 x2 - a1 y1 - a2 y2 (a0 нормирован в 1).
    """
    w0 = 2 * math.pi * f0 / fs
    alpha = math.sin(w0) / (2 * q)
    cw = math.cos(w0)
    if kind == "lowpass":
        b0, b1, b2 = (1 - cw) / 2, 1 - cw, (1 - cw) / 2
    elif kind == "highpass":
        b0, b1, b2 = (1 + cw) / 2, -(1 + cw), (1 + cw) / 2
    elif kind == "notch":
        b0, b1, b2 = 1.0, -2 * cw, 1.0
    elif kind == "peaking":
        big_a = 10 ** (gain_db / 40)
        b0, b1, b2 = 1 + alpha * big_a, -2 * cw, 1 - alpha * big_a
        a0, a1, a2 = 1 + alpha / big_a, -2 * cw, 1 - alpha / big_a
        return b0 / a0, b1 / a0, b2 / a0, a1 / a0, a2 / a0
    else:
        raise ValueError(f"unknown kind {kind!r}")
    a0, a1, a2 = 1 + alpha, -2 * cw, 1 - alpha
    return b0 / a0, b1 / a0, b2 / a0, a1 / a0, a2 / a0


def biquad_apply(x, coef):
    b0, b1, b2, a1, a2 = coef
    x1 = x2 = y1 = y2 = 0.0
    out = []
    for v in x:
        y = b0 * v + b1 * x1 + b2 * x2 - a1 * y1 - a2 * y2
        out.append(y)
        x2, x1 = x1, v
        y2, y1 = y1, y
    return out


def goertzel_power(x, freq, fs):
    """Мощность тона freq в блоке x (алгоритм Гёрцеля, файл 06).

    Возвращает квадрат амплитуды оценки: для синуса амплитуды A
    точно на частоте результат близок к A^2.
    """
    n = len(x)
    w = 2 * math.pi * freq / fs
    coeff = 2 * math.cos(w)
    s1 = s2 = 0.0
    for v in x:
        s = v + coeff * s1 - s2
        s2, s1 = s1, s
    power = s1 * s1 + s2 * s2 - coeff * s1 * s2
    return power * 4.0 / (n * n)


def quantize_q15(value):
    """Float [-1,1) -> Q15 int16 с насыщением. Возвращает (целое, ошибка)."""
    q = int(round(value * 32768))
    q = max(-32768, min(32767, q))
    return q, q / 32768 - value


def _sine(freq, fs, n, amp=1.0, phase=0.0):
    return [amp * math.sin(2 * math.pi * freq * i / fs + phase)
            for i in range(n)]


def _rms(x):
    return math.sqrt(sum(v * v for v in x) / len(x))


def selftest():
    fs, n = 10000.0, 1024
    # FFT: синус точно в бине k=128 (1250 Гц), амплитуда 0,8.
    x = _sine(1250, fs, n, amp=0.8)
    amps = spectrum_amplitudes(x, "rect")
    assert abs(amps[128] - 0.8) < 1e-6, amps[128]
    assert amps[100] < 1e-6
    # Пик между бинами: 1234 Гц, Hann + интерполяция.
    x = _sine(1234, fs, n, amp=0.8)
    freq, amp = peak_frequency(x, fs)
    assert abs(freq - 1234) < 2.0, freq
    assert abs(amp - 0.8) < 0.04, amp
    # Алиасинг: 6000 Гц при fs=10 кГц виден как 4000 Гц.
    x = _sine(6000, fs, n, amp=1.0)
    freq, _amp = peak_frequency(x, fs)
    assert abs(freq - 4000) < 5.0, freq
    # FIR ФНЧ 1 кГц: 100 Гц проходит, 4 кГц подавлен >20 дБ.
    h = fir_lowpass(1000, fs, 81)
    lo = fir_apply(_sine(100, fs, 2000), h)[500:]
    hi = fir_apply(_sine(4000, fs, 2000), h)[500:]
    assert _rms(lo) > 0.65, _rms(lo)          # синус RMS = 0,707
    assert _rms(hi) < 0.07, _rms(hi)
    # Биквад ФНЧ 1 кГц: то же свойство, 2-й порядок.
    coef = biquad_rbj("lowpass", 1000, fs)
    lo = biquad_apply(_sine(100, fs, 2000), coef)[500:]
    hi = biquad_apply(_sine(4000, fs, 2000), coef)[500:]
    assert _rms(lo) > 0.68 and _rms(hi) < 0.05, (_rms(lo), _rms(hi))
    # Notch 50 Гц при fs=1000: тон 50 подавлен, 150 проходит.
    coef = biquad_rbj("notch", 50, 1000, q=10)
    assert _rms(biquad_apply(_sine(50, 1000, 4000), coef)[2000:]) < 0.05
    assert _rms(biquad_apply(_sine(150, 1000, 4000), coef)[2000:]) > 0.6
    # Гёрцель: тон 50 Гц амплитуды 1,0; на 60 Гц заметно слабее.
    x = _sine(50, 1000, 1000, amp=1.0)
    assert abs(goertzel_power(x, 50, 1000) - 1.0) < 0.05
    assert goertzel_power(x, 60, 1000) < 0.05
    # Q15: 0,5 точно, 1,0 насыщается, ошибка мала.
    q, err = quantize_q15(0.5)
    assert q == 16384 and err == 0.0
    q, _err = quantize_q15(1.0)
    assert q == 32767
    print(f"dsp selftest OK (алиасинг 6000 Гц виден как {freq:.1f} Гц)")
    return 0


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    print(__doc__)
