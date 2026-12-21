#!/usr/bin/env python3
"""CANopen (CiA 301): COB-ID, NMT, heartbeat, SDO expedited, PDO.

Кирпич для модуля 41 (файл 02). Только кадры (id + data), без шины:
сверять с анализатором CAN и EDS-файлом устройства. Python stdlib.
    python3 canopen_frames.py --selftest
"""
import struct
import sys

# Команды NMT.
NMT_START = 0x01        # -> Operational
NMT_STOP = 0x02         # -> Stopped
NMT_PREOP = 0x80        # -> Pre-operational
NMT_RESET_NODE = 0x81
NMT_RESET_COMM = 0x82

# Состояния узла в heartbeat (младшие 7 бит).
STATE_BOOTUP = 0x00
STATE_STOPPED = 0x04
STATE_OPERATIONAL = 0x05
STATE_PREOP = 0x7F


def _check_node(node):
    if not 1 <= node <= 127:
        raise ValueError("node-id 1..127")


def cob_id(kind, node):
    """Стандартный COB-ID по виду сообщения и номеру узла."""
    _check_node(node)
    base = {"emcy": 0x080, "tpdo1": 0x180, "rpdo1": 0x200,
            "tpdo2": 0x280, "rpdo2": 0x300, "sdo_tx": 0x580,
            "sdo_rx": 0x600, "heartbeat": 0x700}
    if kind not in base:
        raise ValueError(f"unknown kind {kind!r}")
    return base[kind] + node


def nmt_frame(command, node):
    """Кадр NMT: id 0x000, data [команда, узел]; узел 0 = все."""
    if node != 0:
        _check_node(node)
    return (0x000, bytes([command, node]))


def heartbeat_frame(node, state):
    return (cob_id("heartbeat", node), bytes([state & 0x7F]))


def sdo_read_request(node, index, sub=0):
    """Expedited SDO upload (чтение): команда 0x40, индекс LE, подиндекс."""
    data = struct.pack("<BHB", 0x40, index, sub) + b"\x00" * 4
    return (cob_id("sdo_rx", node), data)


def sdo_write_request(node, index, sub, value, size):
    """Expedited SDO download (запись) 1/2/4 байта.

    Команда: 0x2F (1 байт), 0x2B (2), 0x23 (4).
    """
    cmd = {1: 0x2F, 2: 0x2B, 4: 0x23}.get(size)
    if cmd is None:
        raise ValueError("expedited size 1, 2 or 4")
    payload = (value & ((1 << (8 * size)) - 1)).to_bytes(size, "little")
    data = struct.pack("<BHB", cmd, index, sub) + payload.ljust(4, b"\x00")
    return (cob_id("sdo_rx", node), data)


def parse_sdo_response(can_id, data):
    """Разбор ответа SDO. Возвращает dict или None, если не SDO-ответ.

    Abort (команда 0x80): код ошибки 4 байта LE в data[4:8] --
    смотреть таблицу CiA 301 (например 0x06020000 = объект не существует).
    """
    if not 0x581 <= can_id <= 0x5FF or len(data) != 8:
        return None
    node = can_id - 0x580
    cmd = data[0]
    index, sub = struct.unpack("<HB", data[1:4])
    if cmd == 0x80:
        code = struct.unpack("<I", data[4:8])[0]
        return {"node": node, "abort": code, "index": index, "sub": sub}
    # Ответ на чтение: 0x4F/0x4B/0x43 по размеру 1/2/4, 0x60 -- запись принята.
    size = {0x4F: 1, 0x4B: 2, 0x43: 4}.get(cmd)
    if size:
        value = int.from_bytes(data[4:4 + size], "little")
        return {"node": node, "index": index, "sub": sub,
                "value": value, "size": size}
    if cmd == 0x60:
        return {"node": node, "index": index, "sub": sub, "written": True}
    return {"node": node, "index": index, "sub": sub, "raw_cmd": cmd}


def parse_pdo(can_id, data, layout):
    """Разбор PDO по раскладке [(имя, размер_байт, signed), ...] LE.

    Раскладка -- это маппинг PDO из словаря устройства; здесь она
    задаётся явно, как в проекте после настройки по SDO.
    """
    out, off = {}, 0
    for name, size, signed in layout:
        chunk = data[off:off + size]
        if len(chunk) != size:
            raise ValueError(f"PDO short at {name}")
        out[name] = int.from_bytes(chunk, "little", signed=signed)
        off += size
    out["_cob_id"] = can_id
    return out


def bus_load_percent(bitrate, frames_per_sec, data_len=8):
    """Оценка загрузки шины: кадр ~47 бит служебных + 8*data + stuffing ~15%."""
    bits = (47 + 8 * data_len) * 1.15
    return frames_per_sec * bits / bitrate * 100.0


def selftest():
    assert cob_id("tpdo1", 5) == 0x185
    assert cob_id("sdo_rx", 5) == 0x605
    assert cob_id("heartbeat", 127) == 0x77F
    assert nmt_frame(NMT_START, 5) == (0x000, bytes([0x01, 0x05]))
    assert nmt_frame(NMT_START, 0)[1] == bytes([0x01, 0x00])
    # Чтение фактической позиции привода CiA 402: 0x6064:00, узел 5.
    can_id, data = sdo_read_request(5, 0x6064, 0)
    assert can_id == 0x605 and data.hex() == "4064600000000000", data.hex()
    # Ответ: 4 байта, значение 100000 = 0x000186A0 LE.
    r = parse_sdo_response(0x585, bytes.fromhex("43646000a0860100"))
    assert r["value"] == 100000 and r["index"] == 0x6064, r
    # Запись controlword 0x6040:00 = 0x000F (2 байта).
    can_id, data = sdo_write_request(5, 0x6040, 0, 0x000F, 2)
    assert data.hex() == "2b4060000f000000", data.hex()
    # Abort: объект не существует.
    r = parse_sdo_response(0x585, bytes.fromhex("8000990000000206"))
    assert r["abort"] == 0x06020000, r
    # TPDO привода: statusword u16 + позиция i32.
    p = parse_pdo(0x185, bytes.fromhex("2700a0860100"),
                  [("statusword", 2, False), ("position", 4, True)])
    assert p["statusword"] == 0x0027 and p["position"] == 100000
    # 10 узлов, TPDO+RPDO, цикл 10 мс -> 2000 кадров/с на 500 кбит/с.
    load = bus_load_percent(500_000, 2000)
    assert 45 < load < 60, load
    # Тот же состав в цикле 4 мс физически не влезает (>100%).
    assert bus_load_percent(500_000, 5000) > 100
    print(f"canopen_frames selftest OK (пример загрузки шины {load:.0f}%)")
    return 0


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    print(__doc__)
