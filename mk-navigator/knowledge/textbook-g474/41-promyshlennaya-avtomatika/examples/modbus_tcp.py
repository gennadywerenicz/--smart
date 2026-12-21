#!/usr/bin/env python3
"""Modbus TCP: сборка/разбор кадров MBAP+PDU, исключения, CRC16 для RTU.

Кирпич для модуля 41 (файл 02). Сети здесь нет: только кадры,
чтобы сверять байты с Wireshark и чужим устройством. Python stdlib.
    python3 modbus_tcp.py --selftest
"""
import struct
import sys

FC_READ_HOLDING = 0x03
FC_READ_INPUT = 0x04
FC_WRITE_SINGLE = 0x06
FC_WRITE_MULTIPLE = 0x10

EXCEPTION_NAMES = {
    1: "illegal function", 2: "illegal data address",
    3: "illegal data value", 4: "server failure",
}


def build_read(tid, unit, fc, addr, count):
    """Запрос чтения регистров (FC03/04). tid -- номер транзакции."""
    if fc not in (FC_READ_HOLDING, FC_READ_INPUT):
        raise ValueError("fc must be 03 or 04")
    if not 1 <= count <= 125:
        raise ValueError("count 1..125")
    pdu = struct.pack(">BHH", fc, addr, count)
    return struct.pack(">HHHB", tid, 0, len(pdu) + 1, unit) + pdu


def build_write_single(tid, unit, addr, value):
    """Запрос FC06: записать один holding-регистр."""
    pdu = struct.pack(">BHH", FC_WRITE_SINGLE, addr, value & 0xFFFF)
    return struct.pack(">HHHB", tid, 0, len(pdu) + 1, unit) + pdu


def build_write_multiple(tid, unit, addr, values):
    """Запрос FC16: записать несколько holding-регистров."""
    if not 1 <= len(values) <= 123:
        raise ValueError("1..123 registers")
    data = b"".join(struct.pack(">H", v & 0xFFFF) for v in values)
    pdu = struct.pack(">BHHB", FC_WRITE_MULTIPLE, addr, len(values),
                      len(data)) + data
    return struct.pack(">HHHB", tid, 0, len(pdu) + 1, unit) + pdu


def parse_response(frame):
    """Разбор ответа. Возвращает dict; исключение -- с ключом error.

    Для FC03/04: registers -- список int. Для FC06/16: addr и value/count.
    Бросает ValueError на битом кадре (длина, protocol id).
    """
    if len(frame) < 8:
        raise ValueError("frame too short")
    tid, proto, length, unit = struct.unpack(">HHHB", frame[:7])
    if proto != 0:
        raise ValueError("protocol id != 0: not Modbus TCP")
    if length != len(frame) - 6:
        raise ValueError("MBAP length mismatch")
    fc = frame[7]
    out = {"tid": tid, "unit": unit, "fc": fc & 0x7F}
    if fc & 0x80:  # исключение: старший бит функции + код
        code = frame[8] if len(frame) > 8 else 0
        out["error"] = code
        out["error_name"] = EXCEPTION_NAMES.get(code, "unknown")
        return out
    if fc in (FC_READ_HOLDING, FC_READ_INPUT):
        byte_count = frame[8]
        data = frame[9:9 + byte_count]
        if len(data) != byte_count or byte_count % 2:
            raise ValueError("bad byte count")
        out["registers"] = list(struct.unpack(f">{byte_count // 2}H", data))
    elif fc == FC_WRITE_SINGLE:
        out["addr"], out["value"] = struct.unpack(">HH", frame[8:12])
    elif fc == FC_WRITE_MULTIPLE:
        out["addr"], out["count"] = struct.unpack(">HH", frame[8:12])
    else:
        out["raw_pdu"] = frame[7:]
    return out


def crc16_modbus(data):
    """CRC16 Modbus RTU (полином 0xA001), для шлюза TCP<->RTU."""
    crc = 0xFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return crc


def selftest():
    req = build_read(tid=1, unit=1, fc=FC_READ_HOLDING, addr=100, count=4)
    assert req.hex() == "000100000006010300640004", req.hex()
    # Ответ устройства: 4 регистра 0x000A, 0x0102, 0xFFFF, 0x0000.
    resp = bytes.fromhex("00010000000b010308000a0102ffff0000")
    r = parse_response(resp)
    assert r["tid"] == 1 and r["registers"] == [10, 0x0102, 0xFFFF, 0], r
    # Исключение: адрес вне диапазона.
    exc = bytes.fromhex("000200000003018302")
    r = parse_response(exc)
    assert r["error"] == 2 and r["fc"] == 3, r
    # FC06 и FC16 туда-обратно по форме.
    w = build_write_single(7, 1, 200, 0x1234)
    r = parse_response(w)  # ответ FC06 повторяет запрос
    assert r["addr"] == 200 and r["value"] == 0x1234
    wm = build_write_multiple(8, 1, 0, [1, 2, 3])
    assert wm[7] == 0x10 and wm[12] == 6  # fc, byte count
    # CRC: известный вектор запроса RTU 01 03 00 00 00 0A -> CRC 0xCDC5.
    assert crc16_modbus(bytes.fromhex("01030000000a")) == 0xCDC5
    # Битый кадр не молчит.
    try:
        parse_response(bytes.fromhex("000100010006010300640004"))
        raise AssertionError("protocol id not checked")
    except ValueError:
        pass
    print("modbus_tcp selftest OK")
    return 0


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    print(__doc__)
