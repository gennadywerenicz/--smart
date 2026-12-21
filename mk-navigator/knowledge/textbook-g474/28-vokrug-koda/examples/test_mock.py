"""Тесты без железа: мок порта, гоняются в CI и просто python3.

Проверяют логику send_cmd: чистка буфера, ожидание до \\n, таймаут.
Мок — поддельный объект с тем же интерфейсом, что pyserial Serial:
write/read/reset_input_buffer. Плата для этих тестов не нужна.

Запуск: python3 -m pytest test_mock.py -q   или   python3 test_mock.py
"""
from conftest import send_cmd


class FakeSerial:
    def __init__(self, reply=b"OK\n"):
        self.reply = reply
        self.written = b""
        self.reset_done = False

    def reset_input_buffer(self):
        self.reset_done = True

    def write(self, data):
        self.written += data

    def read(self, _n):
        reply, self.reply = self.reply, b""
        return reply


def test_send_cmd_ok():
    fake = FakeSerial(b"OK\n")
    assert send_cmd(fake, {"cmd": "led", "val": 1}, timeout=1.0) == "OK"
    assert fake.reset_done
    assert fake.written.endswith(b"\n")


def test_send_cmd_timeout():
    fake = FakeSerial(b"")
    try:
        send_cmd(fake, {"cmd": "led", "val": 1}, timeout=0.2)
    except TimeoutError:
        return
    raise AssertionError("ожидался TimeoutError при молчащей плате")


if __name__ == "__main__":
    test_send_cmd_ok()
    test_send_cmd_timeout()
    print("test_mock OK (2 теста, без платы)")
