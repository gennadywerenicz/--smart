"""Главный цикл финальной версии на Pi 5.

Камера -> детектор -> Калман/PID -> G474, команды и heartbeat
25 Гц. Отказ детектора или камеры: луч не включаем, G474 по
watchdog сам гасит луч/ИК и центрирует серво.
"""
import sys
import time

from smart_headlight import config as C
from smart_headlight.control import HeadlightControl
from smart_headlight.detector_adapter import DetectorUnavailable, PiDetector
from smart_headlight.g474_link import G474Link


def open_uart():
    import serial
    return serial.Serial(C.UART_PORT, C.UART_BAUD, timeout=0.02)


def main():
    detector = PiDetector()
    try:
        detector.load()
    except DetectorUnavailable as exc:
        print(f"СТОП: {exc}", file=sys.stderr)
        return 2
    try:
        transport = open_uart()
    except Exception as exc:
        print(f"СТОП: UART {C.UART_PORT} недоступен: {exc}", file=sys.stderr)
        detector.close()
        return 2

    ctl = HeadlightControl()
    link = G474Link(transport=transport)
    period = 1.0 / C.COMMAND_HZ
    try:
        while True:
            start = time.monotonic()
            try:
                detections = detector.detect(start)
            except Exception as exc:
                print(f"детектор отказал: {exc}", file=sys.stderr)
                detections = []
                # Пустой список здесь не «чисто»: контур центрирует и
                # гасит луч, а при молчании сработает watchdog G474.
            cmd = ctl.step(detections, now=time.monotonic())
            link.send(cmd)
            elapsed = time.monotonic() - start
            time.sleep(max(0.0, period - elapsed))
    except KeyboardInterrupt:
        pass
    finally:
        detector.close()
        transport.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
