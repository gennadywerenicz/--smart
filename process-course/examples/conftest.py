"""Фикстура платы для hardware-тестов.

Без платы hardware-тесты пропускаются (skip), CI остаётся зелёным.
Порт задаётся переменной окружения BOARD_PORT, по умолчанию ttyACM0.
"""
import json
import os
import time

import pytest


def send_cmd(ser, cmd, timeout=2.0):
    """Команда JSON одной строкой, ответ ждём до \\n с таймаутом, без sleep."""
    ser.reset_input_buffer()  # чистим ДО команды, не после
    ser.write((json.dumps(cmd) + "\n").encode())
    deadline = time.monotonic() + timeout
    buf = b""
    while time.monotonic() < deadline:
        chunk = ser.read(64)
        if chunk:
            buf += chunk
            if b"\n" in buf:
                return buf.split(b"\n", 1)[0].decode(errors="replace").strip()
    raise TimeoutError(f"Нет ответа за {timeout} с на команду {cmd}, "
                       f"пришло: {buf!r}")


@pytest.fixture(scope="session")
def board():
    port = os.environ.get("BOARD_PORT", "/dev/ttyACM0")
    try:
        import serial
        ser = serial.Serial(port, 115200, timeout=0.1)
    except Exception as exc:  # нет платы/порта/прав — skip, не fail
        pytest.skip(f"Плата недоступна на {port}: {exc}")
    time.sleep(0.5)  # дать плате проснуться после открытия порта
    ser.reset_input_buffer()
    yield ser
    ser.close()
