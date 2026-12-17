"""Проверяемые расчёты для раздела 00-start/elektronshik.

Это учебный калькулятор, а не генератор прошивки: он проверяет диапазоны
PLL G474, ШИМ, кодировку DTG, масштаб ADC/ACS712 и тайм-аут IWDG.
"""

from __future__ import annotations


def pll_g474(source_hz: float, m: int, n: int, r: int) -> dict[str, float]:
    """Вернуть частоты PLL G474 или поднять ValueError вне диапазонов."""
    if not 1 <= m <= 16:
        raise ValueError("PLLM должен быть 1..16")
    if not 8 <= n <= 127:
        raise ValueError("PLLN должен быть 8..127")
    if r not in (2, 4, 6, 8):
        raise ValueError("PLLR для SYSCLK должен быть 2, 4, 6 или 8")

    pll_in = source_hz / m
    vco = pll_in * n
    sysclk = vco / r

    if not 2_660_000 <= pll_in <= 16_000_000:
        raise ValueError(f"вход PLL вне 2.66..16 МГц: {pll_in:.0f} Гц")
    if not 64_000_000 <= vco <= 344_000_000:
        raise ValueError(f"VCO вне 64..344 МГц: {vco:.0f} Гц")
    if sysclk > 170_000_000:
        raise ValueError(f"SYSCLK выше 170 МГц: {sysclk:.0f} Гц")

    return {"pll_in_hz": pll_in, "vco_hz": vco, "sysclk_hz": sysclk}


def pwm(timer_clk_hz: float, psc: int, arr: int, ccr: int | None = None) -> dict[str, float]:
    """Частота и duty edge-aligned PWM mode 1 с активным высоким уровнем."""
    if psc < 0 or arr < 0:
        raise ValueError("PSC и ARR не могут быть отрицательными")
    result = {
        "timer_hz": timer_clk_hz / (psc + 1),
        "pwm_hz": timer_clk_hz / (psc + 1) / (arr + 1),
    }
    if ccr is not None:
        if not 0 <= ccr <= arr + 1:
            raise ValueError("CCR вне 0..ARR+1")
        result["duty"] = ccr / (arr + 1)
    return result


def dtg_decode_ticks(dtg: int) -> int:
    """Декодировать BDTR.DTG в число tDTS по нелинейной таблице STM32."""
    if not 0 <= dtg <= 255:
        raise ValueError("DTG должен быть 0..255")
    if dtg < 128:  # 0xxxxxxx
        return dtg
    if dtg < 192:  # 10xxxxxx
        return (64 + (dtg & 0x3F)) * 2
    if dtg < 224:  # 110xxxxx
        return (32 + (dtg & 0x1F)) * 8
    return (32 + (dtg & 0x1F)) * 16  # 111xxxxx


def dead_time_ns(timer_clk_hz: float, dtg: int, ckd_div: int = 1) -> float:
    """Dead time в нс при заданном делителе CKD таймера."""
    if ckd_div not in (1, 2, 4):
        raise ValueError("CKD divider должен быть 1, 2 или 4")
    t_dts_ns = ckd_div * 1_000_000_000 / timer_clk_hz
    return dtg_decode_ticks(dtg) * t_dts_ns


def adc_code(voltage: float, vref: float = 3.3, bits: int = 12) -> float:
    """Идеальный код ADC без учёта ошибок, шума и насыщения входа."""
    return voltage * ((1 << bits) - 1) / vref


def acs712_20a_voltage(current_a: float, vcc: float = 5.0) -> float:
    """Выход ACS712-20A: VCC/2 + 100 мВ/А при VCC=5 В, ратиометрично."""
    sensitivity = 0.100 * vcc / 5.0
    return vcc / 2.0 + sensitivity * current_a


def iwdg_timeout_s(prescaler: int, reload_value: int, lsi_hz: float = 32_000) -> float:
    """Номинальный тайм-аут IWDG с обязательным RLR + 1."""
    if prescaler not in (4, 8, 16, 32, 64, 128, 256):
        raise ValueError("неверный prescaler IWDG")
    if not 0 <= reload_value <= 0xFFF:
        raise ValueError("RLR должен быть 0..4095")
    return prescaler * (reload_value + 1) / lsi_hz
