#!/usr/bin/env python3
"""Запись лога платы в CSV: время ПК + время МК, ротация по размеру.

Формат строки от платы (log_format=1):
    t_ms,current_ma,temp_c,voltage_mv,state,error
Строки, начинающиеся с '#', и мусор считаются, а не глотаются молча.
Проверка без платы и pyserial: python3 logger.py --selftest
"""
import argparse
import csv
import datetime
import os
import sys

HEADER = ["pc_time", "t_ms", "current_ma", "temp_c",
          "voltage_mv", "state", "error"]
MAX_BYTES = 10 * 1024 * 1024


def parse_line(line):
    parts = line.strip().split(",")
    if len(parts) != 6:
        return None
    try:
        int(parts[0]); int(parts[1]); int(parts[2]); int(parts[3])
    except ValueError:
        return None
    return parts


def open_log(base):
    stamp = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    path = f"{base}_{stamp}.csv"
    f = open(path, "w", newline="", encoding="utf-8")
    writer = csv.writer(f)
    writer.writerow(HEADER)
    f.flush()
    return path, f, writer


def selftest():
    assert parse_line("100,5200,25,48100,RUN,OK") == \
        ["100", "5200", "25", "48100", "RUN", "OK"]
    assert parse_line("мусор") is None
    assert parse_line("1,2,3") is None
    assert parse_line("100,abc,25,48100,RUN,OK") is None
    print("logger selftest OK")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true",
                    help="проверить парсер без платы и выйти")
    ap.add_argument("--port", default="/dev/ttyACM0",
                    help="Nucleo USB CDC обычно ttyACM0")
    ap.add_argument("--baud", type=int, default=115200)
    ap.add_argument("--base", default="log")
    args = ap.parse_args()
    if args.selftest:
        selftest()
        return

    import serial  # pyserial, ставится в venv
    ser = serial.Serial(args.port, args.baud, timeout=1)
    path, f, writer = open_log(args.base)
    bad = 0
    print(f"Пишу в {path}, Ctrl+C — стоп")
    try:
        while True:
            raw = ser.readline().decode(errors="replace").strip()
            if not raw or raw.startswith("#"):
                continue
            parts = parse_line(raw)
            if parts is None:
                bad += 1
                print(f"мусор #{bad}: {raw!r}", file=sys.stderr)
                continue
            pc_time = datetime.datetime.now().isoformat(timespec="milliseconds")
            writer.writerow([pc_time] + parts)
            f.flush()
            print(pc_time, raw)
            if "FAULT" in raw:
                print("!!! FAULT, смотри лог !!!")
            if os.path.getsize(path) > MAX_BYTES:
                f.close()
                path, f, writer = open_log(args.base)
                print(f"Ротация, новый файл {path}")
    except KeyboardInterrupt:
        print(f"\nСтоп, лог в {path}, мусорных строк: {bad}")
    finally:
        f.close()
        ser.close()


if __name__ == "__main__":
    main()
