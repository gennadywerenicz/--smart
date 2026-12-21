#!/usr/bin/env python3
"""Логика периферии без железа: кадр UART с CRC16, адреса I2C, SPI делитель.

Реальный доступ: GPIO libgpiod, I2C /dev/i2c-N, SPI /dev/spidev, UART termios.
Здесь только то, что проверяется тестом на любой машине.
Запуск: python3 periphery.py --selftest
"""
import sys


def crc16_modbus(data: bytes) -> int:
    crc = 0xFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return crc


def uart_frame(cmd: int, payload: bytes) -> bytes:
    """Кадр: AA 55 | len | cmd | payload | crc16 LE (по len..payload)."""
    body = bytes([len(payload) + 1, cmd]) + payload
    crc = crc16_modbus(body)
    return b"\xaa\x55" + body + crc.to_bytes(2, "little")


def uart_parse(frame: bytes):
    if len(frame) < 6 or frame[:2] != b"\xaa\x55":
        return None
    length = frame[2]
    if len(frame) != 3 + length + 2:
        return None
    body, crc_rx = frame[2:-2], int.from_bytes(frame[-2:], "little")
    if crc16_modbus(body) != crc_rx:
        return None
    return frame[3], frame[4:-2]


def i2c_addr_ok(addr: int) -> bool:
    """7-битный адрес; 0x00-0x07 и 0x78-0x7F зарезервированы."""
    return 0x08 <= addr <= 0x77


def spi_clock(bus_hz: int, target_hz: int) -> int:
    """Ближайшая достижимая частота делением на степень двойки (модель)."""
    div = 1
    while bus_hz // (div * 2) >= target_hz and div < 256:
        div *= 2
    return bus_hz // div


def selftest() -> int:
    f = uart_frame(0x10, b"\x01\x02\x03")
    assert uart_parse(f) == (0x10, b"\x01\x02\x03")
    broken = bytearray(f); broken[4] ^= 0xFF
    assert uart_parse(bytes(broken)) is None
    assert uart_parse(b"\x00\x01") is None
    assert i2c_addr_ok(0x76) and not i2c_addr_ok(0xEC) and not i2c_addr_ok(0x02)
    assert spi_clock(48_000_000, 1_000_000) == 1_500_000
    assert spi_clock(48_000_000, 48_000_000) == 48_000_000
    print("periphery selftest OK")
    return 0


if __name__ == "__main__":
    sys.exit(selftest() if "--selftest" in sys.argv else print(__doc__) or 0)
