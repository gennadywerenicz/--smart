#!/usr/bin/env python3
"""ТЗ-8: отправитель образа в учебный recovery-bootloader по UART.

Протокол совпадает с boot_proto.h. CRC здесь только целостность, не
подлинность: подписанный образ проверяет bootloader/приложение своим ключом.
pyserial нужен только для реальной отправки, --self-test работает без него.
"""
import argparse
import binascii
import struct
import sys
import time

ACK = 0x79
NACK = 0x1F
SEQ_MANIFEST = 0xFFFF
SEQ_FINISH = 0xFFFE
CHUNK = 256


def crc16(data: bytes) -> int:
    crc = 0xFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return crc


def manifest(image: bytes, version: int) -> bytes:
    return b"TZ8U" + struct.pack(
        "<III", len(image), binascii.crc32(image) & 0xFFFFFFFF, version
    )


def packet(seq: int, offset: int, payload: bytes) -> bytes:
    if not 1 <= len(payload) <= CHUNK:
        raise ValueError("payload length")
    head = b"D" + struct.pack("<HIH", seq & 0xFFFF, offset, len(payload))
    body = head + payload
    return body + struct.pack("<H", crc16(body))


def finish(image: bytes) -> bytes:
    body = b"E" + struct.pack(
        "<II", len(image), binascii.crc32(image) & 0xFFFFFFFF
    )
    return body + struct.pack("<H", crc16(body))


def parse_response(data: bytes):
    if len(data) != 7 or data[0] not in (ACK, NACK):
        raise ValueError("bad response")
    seq, next_offset = struct.unpack("<HI", data[1:])
    return data[0] == ACK, seq, next_offset


class Sender:
    """transport: write(bytes), read_exact(n, timeout)->bytes."""

    def __init__(self, transport, retries=5, timeout=2.0):
        self.t = transport
        self.retries = retries
        self.timeout = timeout

    def _exchange(self, frame: bytes, want_seq: int):
        last = None
        for _ in range(self.retries):
            self.t.write(frame)
            try:
                ack, seq, next_offset = parse_response(
                    self.t.read_exact(7, self.timeout)
                )
            except (TimeoutError, ValueError) as exc:
                last = exc
                continue
            if seq != want_seq:
                last = ValueError(f"response seq {seq}, want {want_seq}")
                continue
            return ack, next_offset
        raise TimeoutError(f"no valid response for seq {want_seq}") from last

    def send(self, image: bytes, version: int) -> None:
        if len(image) < 8:
            raise ValueError("image too small")
        ack, next_offset = self._exchange(manifest(image, version), SEQ_MANIFEST)
        if not ack or next_offset != 0:
            raise RuntimeError("manifest rejected")
        offset = 0
        seq = 0
        while offset < len(image):
            payload = image[offset : offset + CHUNK]
            ack, next_offset = self._exchange(packet(seq, offset, payload), seq)
            if not ack:
                raise RuntimeError(f"packet {seq} rejected, next={next_offset}")
            if next_offset != offset + len(payload):
                raise RuntimeError(
                    f"packet {seq}: next_offset {next_offset}, "
                    f"want {offset + len(payload)}"
                )
            offset = next_offset
            seq = (seq + 1) & 0xFFFF
        ack, next_offset = self._exchange(finish(image), SEQ_FINISH)
        if not ack or next_offset != len(image):
            raise RuntimeError("finish rejected")


class SerialTransport:
    def __init__(self, port: str, baud: int):
        import serial  # pyserial, только для реальной отправки

        self.ser = serial.Serial(port, baud, timeout=0.1)

    def write(self, data: bytes) -> None:
        self.ser.write(data)
        self.ser.flush()

    def read_exact(self, n: int, timeout: float) -> bytes:
        deadline = time.monotonic() + timeout
        buf = bytearray()
        while len(buf) < n and time.monotonic() < deadline:
            chunk = self.ser.read(n - len(buf))
            if chunk:
                buf += chunk
        if len(buf) != n:
            raise TimeoutError("serial timeout")
        return bytes(buf)


class _FakeTransport:
    """Для self-test: первый ACK пакета 0 теряется, sender повторяет пакет."""

    def __init__(self):
        self.writes = []
        self.pending = []
        self.drop_first_data_ack = True

    def write(self, data: bytes) -> None:
        self.writes.append(data)
        if data.startswith(b"TZ8U"):
            self.pending.append(bytes([ACK]) + struct.pack("<HI", SEQ_MANIFEST, 0))
        elif data.startswith(b"D"):
            seq, offset, length = struct.unpack("<HIH", data[1:9])
            if seq == 0 and self.drop_first_data_ack:
                self.drop_first_data_ack = False
                return
            self.pending.append(
                bytes([ACK]) + struct.pack("<HI", seq, offset + length)
            )
        elif data.startswith(b"E"):
            size = struct.unpack("<I", data[1:5])[0]
            self.pending.append(bytes([ACK]) + struct.pack("<HI", SEQ_FINISH, size))

    def read_exact(self, n: int, timeout: float) -> bytes:
        if not self.pending:
            raise TimeoutError("lost ack")
        return self.pending.pop(0)


def self_test() -> None:
    image = bytes(range(256)) * 2 + b"tail123"
    assert len(manifest(image, 7)) == 16
    assert packet(3, 512, image[512:])[:1] == b"D"
    assert parse_response(bytes([ACK]) + struct.pack("<HI", 3, 519)) == (
        True,
        3,
        519,
    )
    fake = _FakeTransport()
    Sender(fake, retries=3, timeout=0.01).send(image, 7)
    # manifest + пакет0 дважды (потерянный ACK) + пакет1 + пакет2 + finish
    assert len(fake.writes) == 6, fake.writes
    print("flash_sender self-test OK")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("image", nargs="?")
    ap.add_argument("--port")
    ap.add_argument("--baud", type=int, default=115200)
    ap.add_argument("--version", type=int, default=1)
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args(argv)
    if args.self_test:
        self_test()
        return 0
    if not args.image or not args.port:
        ap.error("нужны image и --port, либо --self-test")
    with open(args.image, "rb") as f:
        image = f.read()
    print(f"{args.image}: {len(image)} байт, версия {args.version}")
    print("Сбрось плату в окно bootloader и не отключай питание до конца.")
    Sender(SerialTransport(args.port, args.baud)).send(image, args.version)
    print("Образ принят bootloader. Проверка подписи/запуска — на плате.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
