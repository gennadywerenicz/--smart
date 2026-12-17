"""Hardware-тесты платы. Мотор не запускают, мощность не подают.

Запуск на стенде:  pytest -m hardware -v
Без платы:         тесты пропускаются.
"""
import pytest

from conftest import send_cmd

pytestmark = pytest.mark.hardware


def test_led(board):
    ans = send_cmd(board, {"cmd": "led", "val": 1})
    assert "OK" in ans, f"LED не ответил OK, ответ: {ans!r}"


def test_adc_range(board):
    ans = send_cmd(board, {"cmd": "adc"})
    try:
        val = int(ans.strip())
    except ValueError:
        raise AssertionError(f"ADC вернул не число: {ans!r}")
    assert 0 <= val < 4095, f"ADC вне диапазона 0..4094: {val}"


def test_no_fault_on_start(board):
    ans = send_cmd(board, {"cmd": "status"})
    assert "FAULT" not in ans, f"FAULT сразу после старта: {ans!r}"
