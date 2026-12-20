"""ПЕРИМЕТР v2: меню и служба базы.

  perimetr2            меню цифрами
  perimetr2 run        служба: запись, бот, веб, чистка архива
  perimetr2 check      проверка конфига, ffmpeg, расчёт архива
  perimetr2 prune      чистка архива по кольцу сейчас
"""
import os
import sys
import threading
import time

from .archive import free_gb, promote_buffer, prune
from .config import (camera_mode, gb_per_day, gb_per_day_continuous,
                     load_config, retention_estimate_days)
from .motion import RecordingGate
import json
from .recorder import CameraRecorder, ffmpeg_available, take_snapshot
from .state import BaseState
from .telegram_bot import TelegramBot
from .web import serve

CONFIG_CANDIDATES = ("config.json", "~/perimetr-v2/config.json")


def find_config(argv):
    if len(argv) > 2 and argv[1] in ("run", "check", "prune"):
        return argv[2]
    for path in CONFIG_CANDIDATES:
        path = os.path.expanduser(path)
        if os.path.exists(path):
            return path
    return "config.json"


def check(cfg):
    print(f"Камер в конфиге: {len(cfg['cameras'])}")
    for cam in cfg["cameras"]:
        print(f"  {cam['name']}: {cam['bitrate_mbps']} Мбит/с, "
              f"режим {camera_mode(cam, cfg)}, "
              f"источники {','.join(cam.get('motion_sources', []))}")
    print(f"ffmpeg: {'есть' if ffmpeg_available() else 'НЕТ, поставь: sudo apt install ffmpeg'}")
    print(f"Архив: {cfg['archive_dir']}, свободно {free_gb(cfg['archive_dir']):.0f} ГБ")
    duty = cfg["motion_duty_cycle"]
    per_day = gb_per_day(cfg["cameras"], duty, cfg)
    print(f"Запись по движению (доля движения {duty:.0%}): {per_day:.0f} ГБ/сутки, "
          f"свободного места хватит примерно на "
          f"{retention_estimate_days(cfg['cameras'], free_gb(cfg['archive_dir']), duty, cfg):.0f} суток")
    print(f"Для сравнения постоянная запись всех камер: "
          f"{gb_per_day_continuous(cfg['cameras']):.0f} ГБ/сутки")
    print(f"Telegram: {'настроен' if cfg['telegram_token'] else 'токена нет, тревоги только в журнал'}")
    return 0


def handle_command(cfg, state, bot, chat_id, cmd, args):
    cameras = [c for c in cfg["cameras"] if c["enabled"]]

    def pick(arg):
        if arg and arg.isdigit() and 1 <= int(arg) <= len(cameras):
            return cameras[int(arg) - 1]
        return cameras[0] if cameras else None

    if cmd == "/status":
        st = state.status()
        lines = [f"Охрана: {'включена' if st['armed'] else 'выключена'}"]
        lines += [f"{c['name']}: {'пишет' if c['recording'] else 'нет потока'}"
                  for c in st["cameras"]]
        lines.append(f"Свободно: {free_gb(cfg['archive_dir']):.0f} ГБ")
        bot.send_text("\n".join(lines))
    elif cmd == "/cameras":
        bot.send_text("\n".join(f"{i + 1}. {c['name']}"
                                for i, c in enumerate(cameras)) or "камер нет")
    elif cmd == "/snap":
        cam = pick(args[0] if args else None)
        snap = take_snapshot(cam, cfg["archive_dir"]) if cam else None
        if snap:
            bot.send_photo(snap, cam["name"])
        else:
            bot.send_text("снимок не получился, проверь поток камеры")
    elif cmd == "/arm":
        state.armed = True
        state.log_event("arm", "telegram")
        bot.send_text("Охрана включена")
    elif cmd == "/disarm":
        state.armed = False
        state.log_event("disarm", "telegram")
        bot.send_text("Охрана выключена")
    elif cmd == "/clip":
        bot.send_text("клип: укажи камеру и секунды, например /clip 1 15; "
                      "вырезка из архива в скелете базы — ближайший сегмент целиком")
    elif cmd == "/help":
        bot.send_text("/status /cameras /snap N /clip N сек /arm /disarm")


def poll_motion_inbox(cfg, state, bot, offset):
    """События движения от шлюза узлов и ONVIF-поллера.

    Шлюз C3/S3 и ONVIF-опрос пишут строки JSON в events-inbox.jsonl:
      {"camera": "vorota", "source": "node", "kind": "pir"}
      {"camera": "vorota", "source": "onvif"}
      {"node": "node1", "source": "node", "kind": "reed"}
    Камера ищется по имени или по списку nodes в её конфиге.
    Возвращает новый offset файла. Приоритет источников и склейку
    близких событий делает RecordingGate камеры.
    """
    path = cfg["events_inbox"] or os.path.join(
        cfg["archive_dir"], "events-inbox.jsonl")
    if not os.path.exists(path):
        return offset
    if os.path.getsize(path) < offset:      # файл пересоздали
        offset = 0
    with open(path, encoding="utf-8") as f:
        f.seek(offset)
        lines = f.readlines()
        offset = f.tell()
    for line in lines:
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        source = ev.get("source", "node")
        for cam in cfg["cameras"]:
            if camera_mode(cam, cfg) != "motion":
                continue
            if ev.get("camera") not in (None, cam["name"]):
                continue
            if ev.get("camera") is None and str(ev.get("node")) not in \
                    [str(n) for n in cam.get("nodes", [])]:
                continue
            gate = state.gates.get(cam["name"])
            if gate is None:
                continue
            res = gate.trigger(source, time.time())
            if res["ignored"]:
                continue
            if res["started"]:
                state.log_event("motion", cam["name"],
                                f"{source} {ev.get('kind', '')}".strip())
            if res["alarm"] and state.armed:
                snap = take_snapshot(cam, cfg["archive_dir"])
                if snap:
                    bot.send_photo(snap, f"{cam['name']}: движение ({source})")
                else:
                    bot.send_text(f"{cam['name']}: движение ({source})")
    return offset


def run(cfg):
    state = BaseState(cfg)
    bot = TelegramBot(cfg["telegram_token"], cfg["telegram_chat_ids"])
    for cam in cfg["cameras"]:
        mode = camera_mode(cam, cfg)
        if mode == "off":
            continue
        if mode == "motion":
            # поток пишем короткими сегментами в кольцевой буфер;
            # в архив уезжает только окно события с предысторией
            rec = CameraRecorder(
                cam, cfg["archive_dir"], cfg["buffer_segment_seconds"],
                target_dir=os.path.join(cfg["archive_dir"], ".buffer"))
            state.gates[cam["name"]] = RecordingGate(
                pre_seconds=cfg["pre_record_seconds"],
                post_seconds=cfg["post_record_seconds"],
                merge_seconds=cfg["motion_merge_seconds"],
                alarm_cooldown_seconds=cfg["alarm_cooldown_seconds"],
                allowed_sources=cam.get("motion_sources",
                                        ("node", "onvif", "frame")))
        else:  # continuous
            rec = CameraRecorder(cam, cfg["archive_dir"],
                                 cfg["segment_seconds"])
        state.recorders[cam["name"]] = rec
        rec.start()
    server = serve(cfg, state)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print(f"База работает. Веб: http://{cfg['web_host']}:{cfg['web_port']}/")
    state.log_event("start", "base")
    last_prune = 0
    inbox_offset = 0
    try:
        while True:
            now = time.time()
            for name, rec in state.recorders.items():
                if not rec.alive():
                    state.log_event("stream_lost", name)
                    if state.alarm_allowed(name):
                        bot.send_text(f"Камера {name}: поток пропал, перезапускаю")
                    rec.start()
            # окна записи по движению: перенос сегментов буфера в архив
            for cam in cfg["cameras"]:
                gate = state.gates.get(cam["name"])
                if gate is None:
                    continue
                gate.tick(now)
                keep_from, keep_until = gate.keep_window()
                promote_buffer(cfg["archive_dir"], cam["name"],
                               keep_from, keep_until,
                               cfg["buffer_segment_seconds"], now=now,
                               pre_seconds=cfg["pre_record_seconds"])
            try:
                inbox_offset = poll_motion_inbox(cfg, state, bot, inbox_offset)
            except Exception as exc:  # битый inbox не роняет охрану
                state.log_event("inbox_error", "base", str(exc)[:200])
            try:
                for chat_id, cmd, args in bot.poll_commands():
                    handle_command(cfg, state, bot, chat_id, cmd, args)
            except Exception as exc:  # нет интернета — охрана живёт дальше
                state.log_event("telegram_error", "base", str(exc)[:200])
            if now - last_prune > 3600:
                prune(cfg["archive_dir"], cfg["retention_days"],
                      cfg["disk_free_min_gb"])
                last_prune = now
            time.sleep(5)
    except KeyboardInterrupt:
        pass
    finally:
        for rec in state.recorders.values():
            rec.stop()
        server.shutdown()
    return 0


def menu(cfg):
    while True:
        print("\nПЕРИМЕТР v2")
        print("1. Проверка конфига и архива")
        print("2. Запустить базу (запись, бот, веб)")
        print("3. Чистка архива по кольцу")
        print("0. Выход")
        print("Идея: Геннадий Веренич · Реализация: Muse")
        choice = input("Номер: ").strip()
        if choice == "1":
            check(cfg)
        elif choice == "2":
            return run(cfg)
        elif choice == "3":
            removed = prune(cfg["archive_dir"], cfg["retention_days"],
                            cfg["disk_free_min_gb"])
            print(f"Удалено сегментов: {len(removed)}")
        elif choice == "0":
            return 0


def main(argv=None):
    argv = argv or sys.argv
    cfg = load_config(find_config(argv))
    if len(argv) > 1 and argv[1] == "check":
        return check(cfg)
    if len(argv) > 1 and argv[1] == "run":
        return run(cfg)
    if len(argv) > 1 and argv[1] == "prune":
        removed = prune(cfg["archive_dir"], cfg["retention_days"],
                        cfg["disk_free_min_gb"])
        print(f"Удалено сегментов: {len(removed)}")
        return 0
    return menu(cfg)


if __name__ == "__main__":
    raise SystemExit(main())
