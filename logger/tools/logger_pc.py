#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ЛОГГЕР: программа на ноутбуке.
Приём лога по USB CDC, запись в файл, проверка CRC16,
фильтры по типу/ID, графики датчиков, команды в прибор,
инструкция по проверке разъёма зарядки.

Установка:  pip install pyserial matplotlib
Приём:      python logger_pc.py --port COM5 --out log1.csv
            python logger_pc.py --port /dev/ttyACM0 --out log1.csv
Анализ:     python logger_pc.py --analyze log1.csv
Графики:    python logger_pc.py --analyze log1.csv --plot
Команда:    во время приёма вводи строки: DIAG ON / DIAG OFF /
            OBD 0C / DID 7E0 F190 / DTC 7E0 / STATUS
"""
import argparse, sys, threading, time
from collections import Counter, defaultdict

def crc16(s: str) -> int:
    crc = 0xFFFF
    for ch in s.encode():
        crc ^= ch << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return crc

def parse_line(line: str):
    """Строка вида t,TYPE,поля*CRC -> (t, TYPE, поля) или None если битая."""
    line = line.strip()
    if "*" not in line:
        return None
    body, crc_hex = line.rsplit("*", 1)
    try:
        if crc16(body) != int(crc_hex, 16):
            return None
    except ValueError:
        return None
    parts = body.split(",")
    if len(parts) < 2:
        return None
    return int(parts[0]), parts[1], parts[2:]

def receive(port, out_path, baud=115200):
    import serial
    ser = serial.Serial(port, baud, timeout=1)
    print(f"Подключено {port}, пишу в {out_path}. Команды - с клавиатуры, Ctrl+C - стоп.")
    stop = threading.Event()
    def sender():
        while not stop.is_set():
            try:
                cmd = input()
            except EOFError:
                return
            if cmd.strip():
                ser.write((cmd.strip() + "\n").encode())
    threading.Thread(target=sender, daemon=True).start()
    good = bad = 0
    with open(out_path, "a", encoding="utf-8") as f:
        try:
            while True:
                raw = ser.readline().decode(errors="ignore")
                if not raw.strip():
                    continue
                f.write(raw if raw.endswith("\n") else raw + "\n")
                f.flush()
                if parse_line(raw):
                    good += 1
                    print(raw.strip())
                else:
                    bad += 1
                    print(f"[битая строка, CRC не сошёлся] {raw.strip()}")
        except KeyboardInterrupt:
            stop.set()
            print(f"\nСтоп. Хороших строк: {good}, битых: {bad}, файл: {out_path}")

def analyze(path, plot=False, can_id=None):
    rows, bad = [], 0
    with open(path, encoding="utf-8", errors="ignore") as f:
        for line in f:
            p = parse_line(line)
            if p:
                rows.append(p)
            elif line.strip():
                bad += 1
    print(f"Строк: {len(rows)}, битых (CRC): {bad}")
    types = Counter(t for _, t, _ in rows)
    print("По типам:", dict(types))
    can_ids = Counter()
    sens = []
    for t, typ, fields in rows:
        if typ == "CAN" and len(fields) >= 2:
            can_ids[(fields[0], fields[1])] += 1
        if typ == "SENS":
            sens.append((t, fields))
        if can_id and typ == "CAN" and len(fields) >= 2 and fields[1].upper() == can_id.upper():
            print(t, "CAN", fields)
    print("\nТоп CAN ID (шина, ID, кадров):")
    for (bus, cid), n in can_ids.most_common(30):
        print(f"  шина {bus}  ID {cid}  {n}")
    if sens:
        def col(i):
            return [float(f[i]) for _, f in sens if len(f) > i and f[i] != "NA"]
        for name, i, unit in [("Ток батареи", 0, "А"), ("12 В", 1, "В"),
                              ("Темп.1", 2, "C"), ("Темп.2", 3, "C"),
                              ("Темп.3", 4, "C"), ("Вибрация RMS", 5, "g")]:
            v = col(i)
            if v:
                print(f"{name}: мин {min(v):.2f} макс {max(v):.2f} {unit}, точек {len(v)}")
    if plot:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        t0 = sens[0][0] if sens else 0
        for name, i in [("Ток батареи, А", 0), ("12 В", 1), ("Вибрация, g", 5)]:
            pts = [((t - t0) / 1000, float(f[i])) for t, f in sens
                   if len(f) > i and f[i] != "NA"]
            if pts:
                plt.figure(figsize=(10, 3))
                plt.plot([p[0] for p in pts], [p[1] for p in pts])
                plt.title(name); plt.xlabel("сек"); plt.grid(True)
                fn = f"plot_{i}.png"; plt.savefig(fn); plt.close()
                print("График:", fn)
    connector_instruction()

def connector_instruction():
    print("""
=== ПРОВЕРКА РАЗЪЁМА ЗАРЯДКИ ===
1. Зарядка закончена, вынь разъём из гнезда.
2. Подожди 30 секунд.
3. Приложи переносной DS18B20 к пинам по одному, запиши температуры.
4. Разница между пинами больше 10 градусов - пин перегрет, не заряжай.
5. Пин чёрный, оплавлен, пахнет гарью - разъём в ремонт.
6. Есть тепловизор - сфотографируй, пины должны быть одного цвета.""")

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="ЛОГГЕР: приём и анализ лога")
    ap.add_argument("--port", help="COM-порт прибора, напр. COM5 или /dev/ttyACM0")
    ap.add_argument("--out", default="logger_log.csv")
    ap.add_argument("--analyze", help="файл лога для анализа")
    ap.add_argument("--plot", action="store_true")
    ap.add_argument("--can-id", help="показать только кадры этого ID, hex")
    a = ap.parse_args()
    if a.port:
        receive(a.port, a.out)
    elif a.analyze:
        analyze(a.analyze, a.plot, a.can_id)
    else:
        ap.print_help()
