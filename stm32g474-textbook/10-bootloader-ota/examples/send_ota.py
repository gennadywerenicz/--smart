#!/usr/bin/env python3
"""Отправитель OTA-образа по UART для стенда Nucleo-G474RE.

Протокол: ota_receiver.h. Нужен pyserial только для реальной отправки;
сборка кадров и CRC проверяются без порта функцией self_test().
CRC32 здесь — целостность, не подлинность. Подпись образа в серьёзном
проекте добавляется в манифест и проверяется устройством.
"""

import argparse
import struct
import sys
import zlib

HEADER_SIZE = 13
CHUNK_MAX = 1024
MSG_MANIFEST = 1
MSG_DATA = 2
MSG_FINISH = 3
MSG_ABORT = 4
MSG_ACK = 0x81


def crc16(data: bytes) -> int:
    crc = 0xFFFF
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return crc


def build_frame(msg_type: int, seq: int, offset: int, payload: bytes) -> bytes:
    head = b"OT" + struct.pack("<BHIH", msg_type, seq, offset, len(payload))
    crc = crc16(head[2:] + payload)
    return head + struct.pack("<H", crc) + payload


def parse_ack(frame: bytes) -> tuple[int, int, int]:
    if len(frame) != HEADER_SIZE + 5 or frame[:2] != b"OT" or frame[2] != MSG_ACK:
        raise ValueError("bad ACK frame")
    seq, offset, length, crc = struct.unpack_from("<HIHH", frame, 3)
    if length != 5 or crc16(frame[2:11] + frame[13:]) != crc:
        raise ValueError("bad ACK crc/length")
    status = frame[13]
    next_offset = struct.unpack_from("<I", frame, 14)[0]
    if offset != next_offset:
        raise ValueError("ACK offset mismatch")
    return seq, status, next_offset


def self_test() -> None:
    assert zlib.crc32(b"123456789") & 0xFFFFFFFF == 0xCBF43926
    frame = build_frame(MSG_DATA, 1, 0, b"abc")
    assert len(frame) == HEADER_SIZE + 3
    assert crc16(frame[2:11] + frame[13:]) == struct.unpack_from("<H", frame, 11)[0]
    print("send_ota self-test: OK")


def exchange(port, frame: bytes, expect_seq: int) -> tuple[int, int]:
    port.write(frame)
    ack = port.read(HEADER_SIZE + 5)
    seq, status, next_offset = parse_ack(ack)
    if seq != expect_seq:
        raise RuntimeError(f"ACK seq {seq}, expected {expect_seq}")
    return status, next_offset


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", nargs="?", help="app .bin для неактивного слота")
    parser.add_argument("--port", help="например /dev/ttyACM0")
    parser.add_argument("--baud", type=int, default=115200)
    parser.add_argument("--version", type=lambda s: int(s, 0), required=False,
                        help="монотонная версия образа, например 101")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        self_test()
        return 0
    if not args.image or not args.port or args.version is None:
        parser.error("нужны image, --port и --version")

    try:
        import serial  # pyserial, только для реальной отправки
    except ImportError:
        print("нужен pyserial: поставить в venv, не pip в систему Debian", file=sys.stderr)
        return 2

    image = open(args.image, "rb").read()
    if not 8 <= len(image) <= 216 * 1024:
        print("образ не влезает в слот 216 KiB", file=sys.stderr)
        return 2
    manifest = struct.pack("<III", len(image), zlib.crc32(image) & 0xFFFFFFFF,
                           args.version)

    with serial.Serial(args.port, args.baud, timeout=5) as port:
        status, next_offset = exchange(
            port, build_frame(MSG_MANIFEST, 0, 0, manifest), 0)
        if status != 0:
            print(f"манифест отклонён, статус {status}", file=sys.stderr)
            return 1
        seq = 1
        offset = 0
        while offset < len(image):
            chunk = image[offset:offset + CHUNK_MAX]
            status, next_offset = exchange(
                port, build_frame(MSG_DATA, seq, offset, chunk), seq)
            if status != 0 or next_offset != offset + len(chunk):
                print(f"кусок {seq} отклонён, статус {status}, next {next_offset}",
                      file=sys.stderr)
                return 1
            offset += len(chunk)
            seq += 1
        status, _ = exchange(port, build_frame(MSG_FINISH, seq, 0, b""), seq)
        if status != 0:
            print(f"finish отклонён, статус {status}", file=sys.stderr)
            return 1
    print("образ записан и поставлен pending; перезагрузка — решением приложения")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
