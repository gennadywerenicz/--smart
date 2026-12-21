#!/usr/bin/env python3
"""USB-дескрипторы CDC/HID: сборка и валидация до железа (модуль 42, файл 01).

Строит наборы дескрипторов Full-Speed устройства, проверяет длины,
число интерфейсов/конечных точек, размеры пакетов FS, разбирает
HID report descriptor мыши. Чистый Python stdlib.
    python3 usb_descriptors.py --selftest
"""
import struct
import sys

# Типы дескрипторов.
DT_DEVICE, DT_CONFIG, DT_STRING, DT_INTERFACE, DT_ENDPOINT = 1, 2, 3, 4, 5
DT_IAD, DT_HID, DT_REPORT = 0x0B, 0x21, 0x22
FS_MAX_PACKET_BULK = 64  # Full-Speed bulk/interrupt: не больше 64 байт


def device_descriptor(vid, pid, ep0_size=64, num_configs=1):
    """Device descriptor, 18 байт. VID/PID -- честно под изделие (файл 01)."""
    return struct.pack("<BBHBBBBHHHBBBB", 18, DT_DEVICE, 0x0200, 0, 0, 0,
                       ep0_size, vid, pid, 0x0100, 1, 2, 3, num_configs)


def _endpoint(addr, attr, max_packet, interval=0):
    return struct.pack("<BBBBHB", 7, DT_ENDPOINT, addr, attr,
                       max_packet, interval)


def _interface(num, alt, num_eps, cls, sub, proto):
    return struct.pack("<BBBBBBBBB", 9, DT_INTERFACE, num, alt,
                       num_eps, cls, sub, proto, 0)


def cdc_config():
    """Конфигурация CDC ACM: IAD + управляющий интерфейс (interrupt EP)
    + интерфейс данных (bulk in/out). Возвращает байты конфигурации."""
    iad = struct.pack("<BBBBBBBB", 8, DT_IAD, 0, 2, 0x02, 0x02, 0x01, 0)
    # Управляющий интерфейс: класс CDC 0x02, ACM 0x02, протокол AT 0x01.
    ctrl = _interface(0, 0, 1, 0x02, 0x02, 0x01)
    # Функциональные дескрипторы CDC: header, call mgmt, ACM, union.
    func = (bytes([5, 0x24, 0x00, 0x10, 0x01]) +
            bytes([5, 0x24, 0x01, 0x00, 0x01]) +
            bytes([4, 0x24, 0x02, 0x02]) +
            bytes([5, 0x24, 0x06, 0x00, 0x01]))
    ep_notify = _endpoint(0x82, 0x03, 16, interval=16)   # interrupt IN
    data = _interface(1, 0, 2, 0x0A, 0x00, 0x00)          # CDC Data
    ep_out = _endpoint(0x01, 0x02, 64)                    # bulk OUT
    ep_in = _endpoint(0x81, 0x02, 64)                     # bulk IN
    body = iad + ctrl + func + ep_notify + data + ep_out + ep_in
    total = 9 + len(body)
    # bmAttributes 0x80 = bus-powered; bMaxPower 100 = 200 мА (шаг 2 мА).
    header = struct.pack("<BBHBBBBB", 9, DT_CONFIG, total, 2, 1, 0, 0x80, 100)
    return header + body


# HID report descriptor: мышь, 3 кнопки + X/Y по 8 бит со знаком.
MOUSE_REPORT = bytes([
    0x05, 0x01,        # Usage Page (Generic Desktop)
    0x09, 0x02,        # Usage (Mouse)
    0xA1, 0x01,        # Collection (Application)
    0x09, 0x01,        #   Usage (Pointer)
    0xA1, 0x00,        #   Collection (Physical)
    0x05, 0x09,        #     Usage Page (Button)
    0x19, 0x01,        #     Usage Minimum (1)
    0x29, 0x03,        #     Usage Maximum (3)
    0x15, 0x00,        #     Logical Minimum (0)
    0x25, 0x01,        #     Logical Maximum (1)
    0x95, 0x03,        #     Report Count (3)
    0x75, 0x01,        #     Report Size (1)
    0x81, 0x02,        #     Input (Data,Var,Abs)
    0x95, 0x01,        #     Report Count (1)
    0x75, 0x05,        #     Report Size (5)
    0x81, 0x01,        #     Input (Const) -- выравнивание до байта
    0x05, 0x01,        #     Usage Page (Generic Desktop)
    0x09, 0x30,        #     Usage (X)
    0x09, 0x31,        #     Usage (Y)
    0x15, 0x81,        #     Logical Minimum (-127)
    0x25, 0x7F,        #     Logical Maximum (127)
    0x75, 0x08,        #     Report Size (8)
    0x95, 0x02,        #     Report Count (2)
    0x81, 0x06,        #     Input (Data,Var,Rel)
    0xC0,              #   End Collection
    0xC0,              # End Collection
])


def hid_config(report_len=len(MOUSE_REPORT)):
    """Конфигурация HID: один интерфейс, interrupt IN 8 байт, опрос 10 мс."""
    iface = _interface(0, 0, 1, 0x03, 0x01, 0x02)  # HID, boot, mouse
    hid = struct.pack("<BBHBBBH", 9, DT_HID, 0x0111, 0, 1,
                      DT_REPORT, report_len)
    ep = _endpoint(0x81, 0x03, 8, interval=10)
    body = iface + hid + ep
    header = struct.pack("<BBHBBBBB", 9, DT_CONFIG, 9 + len(body),
                         1, 1, 0, 0x80, 50)  # 100 мА
    return header + body


def validate_config(cfg):
    """Проверка набора: длины сходятся, интерфейсы/EP посчитаны,
    пакеты не больше предела FS. Возвращает список проблем (пустой=ок)."""
    problems = []
    if len(cfg) < 9 or cfg[1] != DT_CONFIG:
        return ["нет заголовка конфигурации"]
    total = struct.unpack("<H", cfg[2:4])[0]
    if total != len(cfg):
        problems.append(f"wTotalLength {total} != фактических {len(cfg)}")
    declared_ifaces = cfg[4]
    off, ifaces, eps = 9, 0, 0
    while off < len(cfg):
        length, dtype = cfg[off], cfg[off + 1]
        if length < 2 or off + length > len(cfg):
            problems.append(f"битая длина дескриптора по смещению {off}")
            break
        if dtype == DT_INTERFACE:
            ifaces += 1
        elif dtype == DT_ENDPOINT:
            eps += 1
            max_packet = struct.unpack("<H", cfg[off + 4:off + 6])[0] & 0x7FF
            attr = cfg[off + 3] & 0x03
            if attr in (0x02, 0x03) and max_packet > FS_MAX_PACKET_BULK:
                problems.append(
                    f"EP 0x{cfg[off + 2]:02X}: пакет {max_packet} > 64 для FS")
        off += length
    # Альтернативные настройки интерфейса считаются отдельными
    # дескрипторами; здесь их нет, сравниваем напрямую.
    if ifaces != declared_ifaces:
        problems.append(f"интерфейсов {ifaces}, заявлено {declared_ifaces}")
    return problems


def parse_report_descriptor(data):
    """Разбор HID report descriptor: список полей Input в битах."""
    fields, size, count = [], 0, 0
    i = 0
    while i < len(data):
        prefix = data[i]
        if prefix & 0xFC == 0xFC or prefix == 0xFE:  # long item, не наш случай
            raise ValueError("long item не поддерживается")
        nbytes = prefix & 0x03
        if nbytes == 3:
            nbytes = 4
        value = int.from_bytes(data[i + 1:i + 1 + nbytes], "little")
        tag, kind = prefix >> 4, (prefix >> 2) & 0x03
        if kind == 1:      # global
            if tag == 0x7:
                size = value
            elif tag == 0x9:
                count = value
        elif kind == 0 and tag == 0x8:  # main: Input
            fields.append({"bits": size * count, "const": bool(value & 1)})
        i += 1 + nbytes
    return fields


def selftest():
    dev = device_descriptor(vid=0x1209, pid=0x0001)  # пример pid.codes-стиля
    assert len(dev) == 18 and dev[7] == 64
    cdc = cdc_config()
    assert validate_config(cdc) == [], validate_config(cdc)
    hid = hid_config()
    assert validate_config(hid) == [], validate_config(hid)
    fields = parse_report_descriptor(MOUSE_REPORT)
    total_bits = sum(f["bits"] for f in fields)
    assert total_bits == 24, fields  # 3 кнопки + 5 выравнивание + X + Y
    assert fields[1]["const"]  # выравнивание помечено Const
    # Валидатор ловит пакет 128 на FS (практика из файла 01).
    broken = bytearray(cdc)
    pos = broken.find(bytes([7, DT_ENDPOINT, 0x81, 0x02]))
    broken[pos + 4] = 128
    assert any("128" in p for p in validate_config(bytes(broken)))
    print("usb_descriptors selftest OK "
          f"(CDC config {len(cdc)} Б, HID config {len(hid)} Б, "
          f"mouse report {total_bits} бит)")
    return 0


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    print(__doc__)
