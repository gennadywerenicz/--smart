#!/usr/bin/env python3
"""Парсер NMEA 0183: GGA/RMC, контрольная сумма, координаты (модуль 42, файл 03).

Чистый Python stdlib.
    python3 gnss_nmea.py --selftest
"""
import sys


def nmea_checksum_ok(line):
    """Проверка XOR-контрольной суммы строки вида $...*HH."""
    line = line.strip()
    if not line.startswith("$") or "*" not in line:
        return False
    body, _, cs = line[1:].partition("*")
    try:
        expected = int(cs[:2], 16)
    except ValueError:
        return False
    x = 0
    for ch in body:
        x ^= ord(ch)
    return x == expected


def _coord(value, hemi):
    """ddmm.mmmm / dddmm.mmmm + полушарие -> десятичные градусы."""
    if not value:
        return None
    v = float(value)
    deg = int(v // 100)
    minutes = v - deg * 100
    dec = deg + minutes / 60.0
    return -dec if hemi in ("S", "W") else dec


def parse_gga(line):
    """GGA: время, позиция, качество фикса, спутники, HDOP, высота."""
    f = line.strip().split("*")[0].split(",")
    if len(f) < 15 or not f[0].endswith("GGA"):
        raise ValueError("not GGA")
    return {
        "time_utc": f[1],
        "lat": _coord(f[2], f[3]),
        "lon": _coord(f[4], f[5]),
        "fix_quality": int(f[6]) if f[6] else 0,  # 0=нет, 1=GPS, 2=DGPS...
        "satellites": int(f[7]) if f[7] else 0,
        "hdop": float(f[8]) if f[8] else None,
        "altitude_m": float(f[9]) if f[9] else None,
    }


def parse_rmc(line):
    """RMC: время, статус A/V, позиция, скорость (узлы), курс, дата."""
    f = line.strip().split("*")[0].split(",")
    if len(f) < 12 or not f[0].endswith("RMC"):
        raise ValueError("not RMC")
    knots = float(f[7]) if f[7] else None
    return {
        "time_utc": f[1],
        "valid": f[2] == "A",          # A=valid, V=void (фикса нет)
        "lat": _coord(f[3], f[4]),
        "lon": _coord(f[5], f[6]),
        "speed_kmh": knots * 1.852 if knots is not None else None,
        "course_deg": float(f[8]) if f[8] else None,
        "date": f[9],                  # ddmmyy
    }


def parse(line):
    """Разбор с обязательной проверкой контрольной суммы.

    Возвращает dict с ключом type или None для прочих предложений.
    Битая сумма -- ValueError: такую строку нельзя верить молча.
    """
    if not nmea_checksum_ok(line):
        raise ValueError("NMEA checksum mismatch")
    kind = line[3:6]
    if kind == "GGA":
        return {"type": "GGA", **parse_gga(line)}
    if kind == "RMC":
        return {"type": "RMC", **parse_rmc(line)}
    return None


# Классические примеры из документации NMEA (позиция 48.1173, 11.5167).
GGA_EXAMPLE = ("$GPGGA,123519,4807.038,N,01131.000,E,1,08,0.9,"
               "545.4,M,46.9,M,,*47")
RMC_EXAMPLE = ("$GPRMC,123519,A,4807.038,N,01131.000,E,022.4,084.4,"
               "230394,003.1,W*6A")


def selftest():
    assert nmea_checksum_ok(GGA_EXAMPLE)
    assert nmea_checksum_ok(RMC_EXAMPLE)
    g = parse(GGA_EXAMPLE)
    assert abs(g["lat"] - 48.1173) < 1e-4, g
    assert abs(g["lon"] - 11.516667) < 1e-4, g
    assert g["fix_quality"] == 1 and g["satellites"] == 8
    assert abs(g["hdop"] - 0.9) < 1e-9 and abs(g["altitude_m"] - 545.4) < 1e-9
    r = parse(RMC_EXAMPLE)
    assert r["valid"] and abs(r["speed_kmh"] - 22.4 * 1.852) < 1e-6
    assert abs(r["course_deg"] - 84.4) < 1e-9 and r["date"] == "230394"
    # Испорченная строка не проходит.
    try:
        parse(GGA_EXAMPLE.replace("4807", "4808"))
        raise AssertionError("checksum not checked")
    except ValueError:
        pass
    # Южное/западное полушарие -- отрицательные градусы.
    assert _coord("3345.000", "S") < 0 and _coord("07030.000", "W") < 0
    print("gnss_nmea selftest OK")
    return 0


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    print(__doc__)
