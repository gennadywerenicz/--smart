#!/usr/bin/env python3
"""Безопасный HIL-стенд низкого напряжения.

Правила: человек рядом весь тест, ограничение тока блока питания,
аппаратная кнопка стопа под рукой, прошивка останавливает мотор при
потере heartbeat и по FAULT/Break сама. Без присмотра не запускать.

Запуск: python3 hil_safe.py --i-am-present --port /dev/ttyACM0
"""
import argparse
import json
import sys
import time

MAX_DURATION_S = 600
MAX_SPEED_RPM = 2000
HEARTBEAT_S = 1.0


def send(ser, cmd):
    ser.write((json.dumps(cmd) + "\n").encode())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", default="/dev/ttyACM0")
    ap.add_argument("--duration", type=int, default=120,
                    help=f"секунд, максимум {MAX_DURATION_S}")
    ap.add_argument("--i-am-present", action="store_true",
                    help="подтверждение: человек у стенда и кнопки стопа")
    args = ap.parse_args()

    if not args.i_am_present:
        sys.exit("Отказ: HIL только с человеком у стенда. "
                 "Добавь --i-am-present, когда будешь рядом.")
    duration = min(args.duration, MAX_DURATION_S)

    import serial
    ser = serial.Serial(args.port, 115200, timeout=0.2)
    # Ступени скорости: одна команда на ступень, по расписанию.
    steps = [(0, 500), (30, 1000), (60, 1500)]
    steps = [(t, min(rpm, MAX_SPEED_RPM)) for t, rpm in steps if t < duration]

    print("Старт HIL. Стоп: Ctrl+C, кнопка стопа на стенде, FAULT, таймаут.")
    start = time.monotonic()
    next_step = 0
    last_heartbeat = 0.0
    last_line_at = start
    try:
        while time.monotonic() - start < duration:
            now = time.monotonic() - start
            if next_step < len(steps) and now >= steps[next_step][0]:
                rpm = steps[next_step][1]
                send(ser, {"cmd": "speed", "val": rpm})
                print(f"{now:.0f} с: скорость {rpm} об/мин")
                next_step += 1
            if now - last_heartbeat >= HEARTBEAT_S:
                send(ser, {"cmd": "heartbeat"})
                last_heartbeat = now
            line = ser.readline().decode(errors="replace").strip()
            if line:
                last_line_at = time.monotonic()
                print(line)
                if "FAULT" in line:
                    print("FAULT от платы, стоп и конец теста.")
                    break
            elif time.monotonic() - last_line_at > 5.0:
                print("Нет строк лога 5 с: связь или плата мертвы, стоп.")
                break
    except KeyboardInterrupt:
        print("Стоп по Ctrl+C.")
    finally:
        try:
            send(ser, {"cmd": "stop"})
        finally:
            ser.close()
    print("HIL закончен, разбери лог теста.")


if __name__ == "__main__":
    main()
