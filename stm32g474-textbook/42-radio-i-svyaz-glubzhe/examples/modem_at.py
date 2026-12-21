#!/usr/bin/env python3
"""AT-модем: парсер ответов/URC и кодирование PSM-таймеров (модуль 42, файл 03).

Логика конечным автоматом: каждая команда ждёт свой финальный ответ
с таймаутом, URC обрабатываются отдельно. Здесь -- чистые функции
разбора, без UART. Python stdlib.
    python3 modem_at.py --selftest
"""
import sys

FINAL_OK = ("OK",)
FINAL_ERROR_PREFIX = ("ERROR", "+CME ERROR", "+CMS ERROR")
URC_PREFIX = ("+CREG:", "+CEREG:", "+CGREG:", "RDY", "+CFUN:",
              "NORMAL POWER DOWN", "+PDP DEACT")


def classify_line(line):
    """'ok' | 'error' | 'urc' | 'info' | 'empty' для строки ответа модема."""
    s = line.strip()
    if not s:
        return "empty"
    if s in FINAL_OK or s == "CONNECT":
        return "ok"
    if s.startswith(FINAL_ERROR_PREFIX):
        return "error"
    if s.startswith(URC_PREFIX):
        return "urc"
    return "info"


def parse_cereg(line):
    """+CEREG: <n>,<stat>[,...] -- регистрация в EPS (LTE).

    stat: 0 не зарегистрирован, 1 домашняя сеть, 2 поиск,
    3 отказ, 5 роуминг. Возвращает stat или None.
    """
    s = line.strip()
    if not s.startswith("+CEREG:"):
        return None
    parts = s.split(":", 1)[1].split(",")
    # Ответ на запрос: n,stat,...; URC: stat,...
    try:
        nums = [int(p) for p in parts[:2]]
    except ValueError:
        return None
    return nums[1] if len(nums) == 2 and nums[0] <= 2 else nums[0]


def parse_csq(line):
    """+CSQ: <rssi>,<ber> -> RSSI в дБм или None (99 = неизвестно).

    rssi 0..31: дБм = -113 + 2*rssi. Это индикатор, не прибор (модуль 20).
    """
    s = line.strip()
    if not s.startswith("+CSQ:"):
        return None
    rssi = int(s.split(":", 1)[1].split(",")[0])
    return None if rssi == 99 else -113 + 2 * rssi


def encode_psm_timer(value, unit_bits):
    """Кодирование таймера PSM (3GPP): байт = (unit << 5) | value.

    TAU (T3412): unit 0=10 мин, 1=1 ч, 2=10 ч, 3=2 с, 4=30 с,
    5=1 мин, 6=320 ч, 7=выключен. Active time (T3324):
    unit 0=2 с, 1=1 мин, 2=6 мин, 7=выключен.
    Возвращает битовую строку 8 символов, как в AT+CPSMS.
    """
    if not 0 <= value <= 31 or not 0 <= unit_bits <= 7:
        raise ValueError("value 0..31, unit 0..7")
    return format((unit_bits << 5) | value, "08b")


def decode_psm_timer(bits):
    """Обратное: битовая строка -> (value, unit)."""
    v = int(bits, 2)
    return v & 0x1F, v >> 5


def cpsms_command(tau_value, tau_unit, active_value, active_unit):
    """AT+CPSMS=1,,,\"<TAU>\",\"<active>\" -- запрос PSM.

    Сеть вправе дать другие значения: фактические читать из
    ответа регистрации, а не верить запросу (файл 03).
    """
    tau = encode_psm_timer(tau_value, tau_unit)
    act = encode_psm_timer(active_value, active_unit)
    return f'AT+CPSMS=1,,,"{tau}","{act}"'


# План инициализации как данные: (команда, таймаут_с, что ждём).
# Регистрация может занять десятки секунд -- таймаут честный.
INIT_PLAN = [
    ("AT", 2, "ok"),
    ("ATE0", 2, "ok"),                 # эхо выключить
    ("AT+CPIN?", 5, "ok"),             # SIM готова (+CPIN: READY)
    ("AT+CEREG=2", 2, "ok"),           # URC регистрации с деталями
    ("AT+CGDCONT=1,\"IP\",\"<APN>\"", 5, "ok"),  # APN оператора
    ("AT+CEREG?", 60, "registered"),   # ждём stat 1 или 5, повторы
    ("AT+CSQ", 2, "ok"),
]


def selftest():
    assert classify_line("OK") == "ok"
    assert classify_line("+CME ERROR: 10") == "error"
    assert classify_line("+CEREG: 1") == "urc"
    assert classify_line("+CSQ: 17,99") == "info"
    assert classify_line("") == "empty"
    assert parse_cereg("+CEREG: 2,1") == 1
    assert parse_cereg("+CEREG: 5") == 5
    assert parse_cereg("+CSQ: 17,99") is None
    assert parse_csq("+CSQ: 17,99") == -79
    assert parse_csq("+CSQ: 99,99") is None
    # TAU 1 час: unit=1, value=1 -> 00100001; active 2 с x2: unit=0,value=2.
    assert encode_psm_timer(1, 1) == "00100001"
    assert decode_psm_timer("00100001") == (1, 1)
    cmd = cpsms_command(1, 1, 2, 0)
    assert cmd == 'AT+CPSMS=1,,,"00100001","00000010"', cmd
    assert all(t > 0 for _c, t, _w in INIT_PLAN)
    print("modem_at selftest OK")
    return 0


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    print(__doc__)
