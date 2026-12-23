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
Мост в avto-diagnost (слои 3/5): родной лог -> широкий CSV + события
            python logger_pc.py --convert log1.csv wide.csv
            python logger_pc.py --convert log1.csv wide.csv --events events.json
            python logger_pc.py --convert log1.csv wide.csv --can-events
Команда:    во время приёма вводи строки: DIAG ON / DIAG OFF /
            OBD 0C / DID 7E0 F190 / DTC 7E0 / STATUS / MARK [заметка]
            MARK ставит метку синхронизации в лог: нажми одновременно
            метку записи в Launch (или скажи вслух время на видео) —
            потом по MARKER в events.json совмещаются два лога.
"""
import argparse, csv, json, sys, threading, time
from collections import Counter, defaultdict
from pathlib import Path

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
    try:
        return int(parts[0]), parts[1], parts[2:]
    except ValueError:
        return None

# --- Мост в avto-diagnost: родной лог -> широкий CSV + events.json ---
# Широкий CSV по ТЗ связки §5.2: t_ms + каналы каноническими именами,
# единицы в имени колонки, пусто = не измерялось (NA датчика), ноль =
# измеренный ноль. Его читает разбор лога слоёв 3/5 как есть.
# SENS прошивки: ток батареи А, бортсеть В, 3x DS18B20 °C, вибрация RMS g.
WIDE_HEADER = ["t_ms", "battery_current_a", "battery_v", "temp1_c",
               "temp2_c", "temp3_c", "vibration_g"]
WIDE_UNITS = {"battery_current_a": "A", "battery_v": "V", "temp1_c": "C",
              "temp2_c": "C", "temp3_c": "C", "vibration_g": "g"}
# EVT-имя прошивки -> тип события ТЗ §5.3
EVT_TYPES = {"MARKER": "manual_marker", "DIAG_ON": "active_diag_command",
             "DIAG_OFF": "active_diag_command", "BOOT": "boot",
             "STATUS": "status", "UNKNOWN_CMD": "unknown_cmd"}


def _num_or_empty(raw):
    """NA/мусор -> пустая ячейка (не измерялось), число -> как в логе."""
    if raw is None or raw.strip() in ("", "NA", "N/A", "-"):
        return "", raw is not None and raw.strip() not in ("", "NA", "N/A", "-")
    try:
        float(raw)
        return raw.strip(), False
    except ValueError:
        return "", True


def _kv_details(fields):
    """Поля вида baud=500/500,drop=3 -> словарь; остальное текстом."""
    details, rest = {}, []
    for f in fields:
        if "=" in f:
            k, v = f.split("=", 1)
            details[k.strip()] = v.strip()
        elif f:
            rest.append(f)
    if rest:
        details["text"] = ",".join(rest)
    return details


def convert(in_path, out_csv, events_path=None, can_events=False):
    """Родной лог v1 -> широкий CSV (SENS) + events.json (всё остальное).

    CAN-кадры по умолчанию в events.json не пишем поштучно: на живой
    шине это тысячи строк, а сами кадры целиком лежат в родном файле
    кейса. В meta кладётся сводка по шинам/ID и честная пометка.
    --can-events включает каждый кадр событием, если нужен именно он.
    DIAG/RS485/PHASE/EVT и неизвестные типы сохраняются полностью.
    Битые по CRC строки считаются и показываются, в CSV не попадают.
    Возвращает словарь статистики (для тестов и печати)."""
    if events_path is None:
        events_path = str(Path(out_csv).with_suffix(".events.json"))
    sens_rows, events = [], []
    types, can_ids = Counter(), Counter()
    bad_crc = bad_values = 0
    with open(in_path, encoding="utf-8", errors="ignore") as f:
        lines = f.readlines()
    for line in lines:
        if not line.strip():
            continue
        p = parse_line(line)
        if not p:
            bad_crc += 1
            continue
        t, typ, fields = p
        types[typ] += 1
        if typ == "SENS":
            row = [t]
            for i in range(6):
                val, bad = _num_or_empty(fields[i] if i < len(fields)
                                         else None)
                bad_values += 1 if bad else 0
                row.append(val)
            sens_rows.append(row)
        elif typ == "CAN":
            bus = fields[0] if fields else "?"
            cid = fields[1] if len(fields) > 1 else "?"
            can_ids[(bus, cid)] += 1
            if can_events:
                events.append({
                    "t_ms": t, "type": "can_frame", "source": "logger-v1",
                    "details": {"bus": bus, "id": cid,
                                "ext": fields[2] if len(fields) > 2 else "",
                                "len": fields[3] if len(fields) > 3 else "",
                                "data_hex": fields[4] if len(fields) > 4
                                else ""},
                    "fields": fields})
        elif typ == "EVT":
            name = fields[0] if fields else ""
            events.append({
                "t_ms": t, "type": EVT_TYPES.get(name, "evt_" + name.lower()),
                "source": "logger-v1", "name": name,
                "details": _kv_details(fields[1:]), "fields": fields})
        elif typ == "DIAG":
            events.append({
                "t_ms": t, "type": "diag_response", "source": "logger-v1",
                "details": {"id": fields[0] if fields else "",
                            "len": fields[1] if len(fields) > 1 else "",
                            "data_hex": fields[2] if len(fields) > 2 else ""},
                "fields": fields})
        elif typ == "RS485":
            crc_ok = len(fields) > 1 and fields[1] == "1"
            events.append({
                "t_ms": t,
                "type": "rs485_frame" if crc_ok else "rs485_error",
                "source": "logger-v1",
                "details": {"len": fields[0] if fields else "",
                            "crc_ok": crc_ok,
                            "data_hex": fields[2] if len(fields) > 2 else ""},
                "fields": fields})
        else:  # PHASE и любой будущий тип: не терять, поля как есть
            events.append({
                "t_ms": t, "type": typ.lower(), "source": "logger-v1",
                "details": {"text": ",".join(fields)}, "fields": fields})
    with open(out_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(WIDE_HEADER)
        w.writerows(sens_rows)
    meta = {
        "source_file": str(in_path), "source": "logger-v1",
        "converter": "logger_pc.py --convert",
        "wide_csv": str(out_csv), "channels": WIDE_HEADER[1:],
        "units": WIDE_UNITS, "sens_rows": len(sens_rows),
        "lines_by_type": dict(types), "bad_crc_lines": bad_crc,
        "bad_values": bad_values,
        "can_frames_total": sum(can_ids.values()),
        "can_by_bus_id": {f"bus{bus}/0x{cid}": n
                          for (bus, cid), n in can_ids.most_common()},
        "can_note": ("каждый CAN-кадр событием ниже" if can_events else
                     "CAN-кадры поштучно не в events.json: целиком в "
                     "родном файле лога, здесь сводка по шинам/ID; "
                     "--can-events включит каждый кадр"),
        "sync_note": "метки MARK ищи в events типом manual_marker",
    }
    with open(events_path, "w", encoding="utf-8") as f:
        json.dump({"meta": meta, "events": events}, f,
                  ensure_ascii=False, indent=1)
    stats = {"sens_rows": len(sens_rows), "events": len(events),
             "bad_crc": bad_crc, "bad_values": bad_values,
             "types": dict(types), "can_frames": sum(can_ids.values()),
             "markers": sum(1 for e in events
                            if e["type"] == "manual_marker"),
             "out_csv": str(out_csv), "events_path": str(events_path)}
    return stats


def receive(port, out_path, baud=115200):
    import serial
    ser = serial.Serial(port, baud, timeout=1)
    print(f"Подключено {port}, пишу в {out_path}. Команды - с клавиатуры, Ctrl+C - стоп.")
    print("MARK [заметка] - метка синхронизации в лог (одновременно с "
          "меткой Launch). DIAG ON/OFF - диагностика по команде.")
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
    ap.add_argument("--convert", nargs=2, metavar=("LOG", "WIDE_CSV"),
                    help="родной лог -> широкий CSV для avto-diagnost "
                         "плюс events.json рядом")
    ap.add_argument("--events", help="куда писать события "
                                     "(по умолчанию WIDE_CSV.events.json, "
                                     "например events.json)")
    ap.add_argument("--can-events", action="store_true",
                    help="писать каждый CAN-кадр событием в events.json "
                         "(по умолчанию только сводка по шинам/ID)")
    a = ap.parse_args()
    if a.port:
        receive(a.port, a.out)
    elif a.convert:
        st = convert(a.convert[0], a.convert[1], a.events, a.can_events)
        print(f"Широкий CSV: {st['out_csv']} "
              f"(строк SENS: {st['sens_rows']})")
        print(f"События: {st['events_path']} (событий: {st['events']}, "
              f"меток MARK: {st['markers']})")
        print(f"По типам: {st['types']}; CAN-кадров: {st['can_frames']}; "
              f"битых по CRC строк: {st['bad_crc']}; "
              f"битых значений SENS: {st['bad_values']}")
        if st["sens_rows"] == 0:
            print("ВНИМАНИЕ: строк SENS нет — широкий CSV пустой, "
                  "разбирать слоям 3/5 нечего. Проверь, что лог именно "
                  "Logger v1 и датчики были включены.")
    elif a.analyze:
        analyze(a.analyze, a.plot, a.can_id)
    else:
        ap.print_help()
