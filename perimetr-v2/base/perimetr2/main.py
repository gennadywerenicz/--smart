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
from .motion import (SOURCE_PRIORITY, FrameMotionSource, RecordingGate,
                     frame_cameras)
import json
from .recorder import (CameraRecorder, ffmpeg_available, make_clip,
                       take_snapshot)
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
    frame = frame_cameras(cfg, camera_mode)
    if frame:
        print(f"Детект по кадрам (frame) на базе: "
              f"{', '.join(c['name'] for c in frame)}, кадр "
              f"{cfg['frame_width']}x{cfg['frame_height']} каждые "
              f"{cfg['frame_interval_seconds']} с, порог "
              f"{cfg['motion_threshold']:.0%}; второе RTSP-подключение "
              f"и декодирование на базе")
    print("Источники node/onvif: события ждём в events-inbox.jsonl от "
          "внешнего шлюза узлов/ONVIF-поллера, в базе их производителя нет")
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
        handle_clip(cfg, bot, cameras, args)
    elif cmd == "/help":
        bot.send_text("/status /cameras /snap N /clip N сек /arm /disarm")


# Потолок файла для Telegram Bot API — 50 МБ; клип больше не шлём,
# честно говорим размер вместо молчаливой ошибки API.
TELEGRAM_VIDEO_MAX_BYTES = 49 * 1024 * 1024


def handle_clip(cfg, bot, cameras, args):
    """/clip [камера] [секунды]: последние секунды последнего
    закрытого сегмента архива камеры — видео в чат."""
    if not cameras:
        bot.send_text("клип: камер в конфиге нет")
        return
    cam_arg = args[0] if args else "1"
    sec_arg = args[1] if len(args) > 1 else "15"
    if not cam_arg.isdigit() or not 1 <= int(cam_arg) <= len(cameras):
        bot.send_text(f"клип: камера — номер 1..{len(cameras)} "
                      f"(список /cameras), например /clip 1 15")
        return
    if not sec_arg.isdigit() or int(sec_arg) < 1:
        bot.send_text("клип: секунды — целое число, например /clip 1 15")
        return
    seconds = int(sec_arg)
    if seconds > cfg["clip_max_seconds"]:
        bot.send_text(f"клип: максимум {cfg['clip_max_seconds']} с "
                      f"(clip_max_seconds в конфиге), попросил {seconds}")
        return
    cam = cameras[int(cam_arg) - 1]
    clip_path, segment_or_reason = make_clip(cfg["archive_dir"],
                                             cam["name"], seconds)
    if clip_path is None:
        bot.send_text(f"клип: {segment_or_reason}")
        return
    size = os.path.getsize(clip_path)
    if size > TELEGRAM_VIDEO_MAX_BYTES:
        bot.send_text(f"клип получился {size // 1048576} МБ, Telegram "
                      f"ботом принимает до 50 МБ; файл остался на базе: "
                      f"clips/{os.path.basename(clip_path)}")
        return
    caption = (f"{cam['name']}: последние до {seconds} с из сегмента "
               f"{os.path.basename(os.path.dirname(segment_or_reason))}/"
               f"{os.path.basename(segment_or_reason)}")
    try:
        sent = bot.send_video(clip_path, caption)
    except Exception as exc:    # сеть/API: честно текстом, файл не теряем
        bot.send_text(f"клип вырезан, но не отправился: {exc}; файл на "
                      f"базе: clips/{os.path.basename(clip_path)}")
        return
    if sent:
        os.unlink(clip_path)    # копия уже в Telegram, диск не пухнет
    else:
        bot.send_text(f"клип вырезан, но бот не настроен; файл на базе: "
                      f"clips/{os.path.basename(clip_path)}")


def handle_motion_event(cfg, state, bot, cam, source, kind="", now=None):
    """Одно событие движения любой природы: ворота записи, журнал,
    тревога со снимком. Общая логика для inbox (node/onvif) и
    frame-детекта базы, чтобы тревоги не расходились по источникам."""
    gate = state.gates.get(cam["name"])
    if gate is None:
        return None
    with state.motion_lock:
        res = gate.trigger(source, time.time() if now is None else now)
        if res["ignored"]:
            return res
        if res["started"]:
            state.log_event("motion", cam["name"],
                            f"{source} {kind}".strip())
        alarm = res["alarm"] and state.armed
    if alarm:
        snap = take_snapshot(cam, cfg["archive_dir"])
        if snap:
            bot.send_photo(snap, f"{cam['name']}: движение ({source})")
        else:
            bot.send_text(f"{cam['name']}: движение ({source})")
    return res


def frame_worker(cfg, state, bot, cam, stop_event):
    """Поток frame-детекта одной камеры: малый серый кадр с RTSP
    каждые frame_interval_seconds, движение — в те же ворота и
    тревогу, что события inbox. Камера не отвечает — пауза растёт
    (потолок 60 с), в журнал одна запись на серию сбоев, не спам."""
    source = FrameMotionSource(
        cam, threshold=cfg["motion_threshold"],
        width=cfg["frame_width"], height=cfg["frame_height"],
        timeout_seconds=cfg["frame_timeout_seconds"])
    interval = cfg["frame_interval_seconds"]
    failures = 0
    while not stop_event.is_set():
        started = time.time()
        try:
            motion = source.poll_once(started)
        except Exception as exc:    # детект не роняет охрану
            motion = None
            if failures == 0:
                state.log_event("frame_error", cam["name"], str(exc)[:200])
        if motion is None:
            if failures == 0:
                state.log_event("frame_error", cam["name"],
                                "кадр с RTSP не получился")
            failures += 1
            delay = min(60, interval * 2 ** failures)
        else:
            if failures:
                state.log_event("frame_recovered", cam["name"])
            failures = 0
            if motion:
                try:
                    handle_motion_event(cfg, state, bot, cam, "frame",
                                        now=started)
                except Exception as exc:
                    state.log_event("frame_error", cam["name"],
                                    str(exc)[:200])
            delay = max(0.0, interval - (time.time() - started))
        stop_event.wait(delay)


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
        if source not in SOURCE_PRIORITY:
            continue            # мусор в inbox не зацикливает обработку
        for cam in cfg["cameras"]:
            if camera_mode(cam, cfg) != "motion":
                continue
            if ev.get("camera") not in (None, cam["name"]):
                continue
            if ev.get("camera") is None and str(ev.get("node")) not in \
                    [str(n) for n in cam.get("nodes", [])]:
                continue
            handle_motion_event(cfg, state, bot, cam, source,
                                kind=str(ev.get("kind", "")))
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
    # frame-детект из коробки: поток на камеру motion с frame в
    # источниках; node/onvif по-прежнему ждут внешнего производителя
    # событий в events-inbox.jsonl (шлюз узлов, ONVIF-поллер)
    stop_event = threading.Event()
    for cam in frame_cameras(cfg, camera_mode):
        threading.Thread(target=frame_worker,
                         args=(cfg, state, bot, cam, stop_event),
                         daemon=True, name=f"frame-{cam['name']}").start()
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
                # папки сегодня+завтра: ffmpeg папку дня сам не создаёт,
                # без этого запись умирает, в т.ч. на переходе полночи
                rec.ensure_dirs(now)
                exit_info = rec.check_exit(now)
                if exit_info is not None:
                    code, delay, failures = exit_info
                    state.log_event(
                        "stream_lost", name,
                        f"ffmpeg код {code}, падений подряд {failures}, "
                        f"перезапуск через {delay} с, причина в "
                        f"logs/{name}-ffmpeg.log")
                    if state.alarm_allowed(name):
                        bot.send_text(f"Камера {name}: поток пропал "
                                      f"(ffmpeg код {code}), перезапуск "
                                      f"через {delay} с")
                if rec.should_restart(now):
                    rec.start(now)
            # окна записи по движению: перенос сегментов буфера в архив
            for cam in cfg["cameras"]:
                gate = state.gates.get(cam["name"])
                if gate is None:
                    continue
                with state.motion_lock:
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
        stop_event.set()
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
