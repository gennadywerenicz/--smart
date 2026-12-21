#!/usr/bin/env python3
"""Связка радиоуправления с базой «ПЕРИМЕТР v2» (копипаст-пример).

Схема: плата TX воткнута USB в мини-ПК базы. RX стоит у ворот/объекта:
  - выходы RX = исполнительные (свет, сирена, замок — через реле);
  - входы-датчики RX (PIR, геркон) приходят телеметрией в TX,
    TX печатает их в USB-лог строкой вида:
      I (...) rc: TLM batt=7400мВ rssi_rx=-67 link=92% state=1 inputs=0x1
  - этот скрипт читает лог, по фронту бита inputs пишет событие в
    events-inbox.jsonl базы (тот же формат, что ждёт perimetr-v2),
    а команды базе->выходам шлёт в TX строками SET/CLR.

Использование:
  pip install pyserial
  python3 rc_perimetr_bridge.py --port /dev/ttyACM0 \
      --inbox ~/perimetr-archive/events-inbox.jsonl
  # из другого терминала/скрипта базы: включить канал 1 (свет) на 60 с:
  python3 rc_perimetr_bridge.py --port /dev/ttyACM0 --set 1 1
  python3 rc_perimetr_bridge.py --selftest

Идея: Геннадий Веренич · Реализация: Muse
"""
import argparse
import json
import re
import sys
import time

# Бит inputs -> событие базы. node должен совпадать со списком nodes
# камеры в конфиге perimetr-v2, kind — свободная строка (pir/reed/...).
INPUT_EVENTS = {
    0: {"node": "rc-rx", "source": "node", "kind": "pir"},
    1: {"node": "rc-rx", "source": "node", "kind": "reed"},
    # 2: {"node": "rc-rx", "source": "node", "kind": "tamper"},
}

TLM_RE = re.compile(r"TLM\b(.*)")
KV_RE = re.compile(r"(\w+)=([-\w.%]+)")


def parse_tlm(line):
    """Строка лога TX -> dict телеметрии или None."""
    m = TLM_RE.search(line)
    if not m:
        return None
    out = {}
    for k, v in KV_RE.findall(m.group(1)):
        v = v.rstrip("%")
        try:
            out[k] = int(v, 0)
        except ValueError:
            digits = "".join(c for c in v if c.isdigit() or c == "-")
            out[k] = int(digits) if digits.strip("-") else v
    return out


def write_event(inbox_path, event):
    with open(inbox_path, "a", encoding="utf-8") as f:
        f.write(json.dumps(event, ensure_ascii=False) + "\n")


def run_bridge(port, inbox):
    import serial  # pyserial; импорт здесь, чтобы --selftest жил без него
    ser = serial.Serial(port, 115200, timeout=1)
    prev_inputs = 0
    last_tlm = 0.0
    print(f"мост: {port} -> {inbox}; Ctrl+C — выход", file=sys.stderr)
    while True:
        raw = ser.readline().decode("utf-8", "replace").strip()
        if not raw:
            if time.time() - last_tlm > 5:
                print("ВНИМАНИЕ: телеметрии нет >5 с (RX выключен/далеко?)",
                      file=sys.stderr)
                last_tlm = time.time()  # не спамить
            continue
        tlm = parse_tlm(raw)
        if tlm is None:
            continue
        last_tlm = time.time()
        inputs = int(tlm.get("inputs", 0))
        rising = inputs & ~prev_inputs
        for bit, event in INPUT_EVENTS.items():
            if rising & (1 << bit):
                write_event(inbox, event)
                print(f"событие: {event}", file=sys.stderr)
        prev_inputs = inputs


def send_command(port, cmd):
    import serial
    with serial.Serial(port, 115200, timeout=1) as ser:
        ser.write((cmd + "\n").encode())
        time.sleep(0.2)


def selftest():
    line = "I (12345) rc: TLM batt=7400мВ rssi_rx=-67 link=92% state=1 inputs=0x3"
    tlm = parse_tlm(line)
    assert tlm["inputs"] == 3 and tlm["link"] == 92 and tlm["rssi_rx"] == -67, tlm
    assert parse_tlm("I (1) boot: мусор") is None
    print("selftest OK:", tlm)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--port", default="/dev/ttyACM0")
    ap.add_argument("--inbox", help="путь events-inbox.jsonl базы perimetr-v2")
    ap.add_argument("--set", nargs=2, type=int, metavar=("CH", "0|1"),
                    help="принудительно включить/выключить канал RX и выйти")
    ap.add_argument("--clr", type=int, metavar="CH",
                    help="вернуть канал физическому входу TX и выйти")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        selftest()
    elif a.set:
        send_command(a.port, f"SET {a.set[0]} {a.set[1]}")
    elif a.clr:
        send_command(a.port, f"CLR {a.clr}")
    elif a.inbox:
        run_bridge(a.port, a.inbox)
    else:
        ap.error("нужен --inbox, --set, --clr или --selftest")


if __name__ == "__main__":
    main()
