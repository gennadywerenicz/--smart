import json
import os
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "base"))

from perimetr2 import main as main_mod
from perimetr2.archive import (latest_closed_segment, list_segments,
                               promote_buffer, prune, segment_path,
                               segment_start_time)
from perimetr2.config import (ConfigError, camera_mode, gb_per_day,
                              gb_per_day_continuous, load_config, validate)
from perimetr2.motion import (FrameMotionSource, MotionDetector,
                              RecordingGate, changed_fraction, frame_cameras,
                              frame_command, parse_node_event,
                              parse_onvif_motion)
from perimetr2.recorder import (CameraRecorder, clip_command,
                                ensure_day_dirs, make_clip, record_command,
                                restart_delay_seconds, snapshot_command)
from perimetr2.state import BaseState
from perimetr2.telegram_bot import parse_command


def base_cfg(**over):
    cfg = {"archive_dir": tempfile.mkdtemp(), "segment_seconds": 600,
           "retention_days": 14, "disk_free_min_gb": 0,
           "record_mode": "motion", "alarm_cooldown_seconds": 120,
           "armed": True, "cameras": []}
    cfg.update(over)
    return cfg


class ConfigTest(unittest.TestCase):
    def test_gb_per_day(self):
        cams = [{"bitrate_mbps": 2.0, "enabled": True,
                 "record_mode": "continuous"}] * 4
        self.assertAlmostEqual(gb_per_day(cams), 86.4, places=1)

    def test_bad_rtsp(self):
        with self.assertRaises(ConfigError):
            validate(base_cfg(cameras=[{"name": "a", "rtsp_url": "http://x"}]))

    def test_duplicate_names(self):
        cam = {"name": "a", "rtsp_url": "rtsp://x"}
        with self.assertRaises(ConfigError):
            validate(base_cfg(cameras=[cam, dict(cam)]))

    def test_load_example(self):
        path = os.path.join(os.path.dirname(__file__), "..", "config.example.json")
        cfg = load_config(path)
        self.assertEqual(len(cfg["cameras"]), 2)


class ArchiveTest(unittest.TestCase):
    def make_segment(self, root, cam, day, name, age_days):
        path = os.path.join(root, cam, day, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(b"x" * 100)
        old = time.time() - age_days * 86400
        os.utime(path, (old, old))
        return path

    def test_prune_by_age_keeps_foreign(self):
        root = tempfile.mkdtemp()
        old = self.make_segment(root, "vorota", "2026-12-01", "120000.mp4", 30)
        new = self.make_segment(root, "vorota", "2026-12-20", "120000.mp4", 1)
        foreign = os.path.join(root, "vorota", "2026-12-01", "notes.txt")
        with open(foreign, "w") as f:
            f.write("не трогать")
        removed = prune(root, retention_days=14, disk_free_min_gb=0)
        self.assertEqual(removed, [old])
        self.assertTrue(os.path.exists(new))
        self.assertTrue(os.path.exists(foreign))

    def test_segment_path_shape(self):
        path = segment_path("/arhiv", "vorota", time.localtime(0))
        self.assertTrue(path.startswith("/arhiv/vorota/"))
        self.assertTrue(path.endswith(".mp4"))
        self.assertEqual(len(list_segments("/nonexistent")), 0)


class MotionTest(unittest.TestCase):
    def test_changed_fraction(self):
        self.assertEqual(changed_fraction(b"\x00" * 100, b"\x00" * 100), 0)
        self.assertEqual(changed_fraction(b"\x00" * 100, b"\xff" * 100), 1)

    def test_detector_hold(self):
        det = MotionDetector(threshold=0.02, hold_seconds=30)
        self.assertFalse(det.feed(b"\x00" * 100, now=0))
        self.assertTrue(det.feed(b"\xff" * 100, now=1))
        self.assertTrue(det.feed(b"\xff" * 100, now=20))   # хвост записи
        self.assertFalse(det.feed(b"\xff" * 100, now=100))


class RecorderTest(unittest.TestCase):
    def test_record_command_no_reencode(self):
        cmd = record_command("rtsp://cam/stream", "/a/%H%M%S.mp4", 600)
        self.assertIn("tcp", cmd)
        self.assertEqual(cmd[cmd.index("-c") + 1], "copy")
        self.assertIn("segment", cmd)

    def test_snapshot_command(self):
        cmd = snapshot_command("rtsp://cam/stream", "/a/snap.jpg")
        self.assertIn("1", cmd)


class TelegramTest(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(parse_command("/snap 2"), ("/snap", ["2"]))
        self.assertEqual(parse_command("/status@mybot"), ("/status", []))
        self.assertEqual(parse_command("привет"), (None, []))
        self.assertEqual(parse_command("/hack"), (None, []))


class StateTest(unittest.TestCase):
    def test_alarm_cooldown_and_disarm(self):
        state = BaseState(base_cfg())
        self.assertTrue(state.alarm_allowed("vorota", now=1000))
        self.assertFalse(state.alarm_allowed("vorota", now=1010))
        self.assertTrue(state.alarm_allowed("vorota", now=2000))
        state.armed = False
        self.assertFalse(state.alarm_allowed("dvor", now=3000))

    def test_event_log(self):
        state = BaseState(base_cfg())
        state.log_event("alarm", "vorota", "движение")
        with open(state.events_path, encoding="utf-8") as f:
            record = json.loads(f.readline())
        self.assertEqual(record["source"], "vorota")


if __name__ == "__main__":
    unittest.main()


class MotionRecordingTest(unittest.TestCase):
    def test_default_mode_is_motion_and_per_camera(self):
        cfg = validate(base_cfg(cameras=[
            {"name": "a", "rtsp_url": "rtsp://x"},
            {"name": "b", "rtsp_url": "rtsp://y", "record_mode": "continuous"},
            {"name": "c", "rtsp_url": "rtsp://z", "record_mode": "off"},
            {"name": "d", "rtsp_url": "rtsp://w", "record_mode": "always"},
        ]))
        modes = {c["name"]: c["record_mode"] for c in cfg["cameras"]}
        self.assertEqual(modes, {"a": "motion", "b": "continuous",
                                 "c": "off", "d": "continuous"})
        with self.assertRaises(ConfigError):
            validate(base_cfg(cameras=[{"name": "a", "rtsp_url": "rtsp://x",
                                        "record_mode": "иногда"}]))

    def test_gb_per_day_motion_vs_continuous(self):
        cams = [{"bitrate_mbps": 2.0, "enabled": True,
                 "record_mode": "motion"}] * 4
        self.assertAlmostEqual(gb_per_day_continuous(cams), 86.4, places=1)
        self.assertAlmostEqual(gb_per_day(cams, motion_duty_cycle=0.15),
                               86.4 * 0.15, places=1)
        off = [{"bitrate_mbps": 2.0, "enabled": True, "record_mode": "off"}]
        self.assertEqual(gb_per_day(off), 0)

    def test_gate_pre_post_merge_antispam(self):
        gate = RecordingGate(pre_seconds=15, post_seconds=30,
                             merge_seconds=60, alarm_cooldown_seconds=120)
        r = gate.trigger("frame", now=1000)
        self.assertTrue(r["started"] and r["alarm"])
        self.assertEqual((r["keep_from"], r["keep_until"]), (985, 1030))
        # источник с высшим приоритетом внутри события
        r = gate.trigger("node", now=1010)
        self.assertTrue(r["merged"] and not r["alarm"])   # антиспам
        self.assertEqual(r["source"], "node")
        self.assertFalse(gate.tick(now=1039))              # хвост ещё идёт
        self.assertTrue(gate.tick(now=1041))               # окно закрылось
        # близкое событие склеивается, начало окна не теряется
        r = gate.trigger("onvif", now=1070)
        self.assertTrue(r["merged"] and not r["started"])
        self.assertEqual(r["keep_from"], 985)
        self.assertTrue(gate.tick(now=1101))
        # далёкое событие — новое, тревога снова разрешена
        r = gate.trigger("node", now=1300)
        self.assertTrue(r["started"] and r["alarm"])

    def test_gate_ignored_source(self):
        gate = RecordingGate(allowed_sources=("node",))
        self.assertTrue(gate.trigger("frame", now=0)["ignored"])
        self.assertFalse(gate.active)

    def test_parse_events(self):
        self.assertEqual(parse_node_event("NODE node1 PIR 1")["kind"], "pir")
        self.assertIsNone(parse_node_event("NODE node1 PIR 0"))
        self.assertIsNone(parse_node_event("мусор"))
        self.assertTrue(parse_onvif_motion(
            '<Topic>tns1:VideoSource/MotionAlarm</Topic>'
            '<SimpleItem Name="State" Value="true"/>'))
        self.assertFalse(parse_onvif_motion(
            'MotionAlarm <SimpleItem Name="IsMotion" Value="false"/>'))
        self.assertIsNone(parse_onvif_motion("<Topic>Audio</Topic>"))

    def test_promote_buffer_keeps_window_only(self):
        root = tempfile.mkdtemp()
        base = time.mktime(time.strptime("2026-12-20 12:00:00",
                                         "%Y-%m-%d %H:%M:%S"))
        # буфер: сегменты по 10 с от 11:59:00 до 12:01:00
        for i in range(13):
            start = base - 60 + i * 10
            path = os.path.join(root, ".buffer", "vorota",
                                time.strftime("%Y-%m-%d", time.localtime(start)),
                                time.strftime("%H%M%S", time.localtime(start))
                                + ".mp4")
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.write(b"x" * 10)
        self.assertEqual(segment_start_time(
            "/a/vorota/2026-12-20/120000.mp4"), base)
        # событие в 12:00:00, предыстория 15 с, хвост 30 с
        promoted, removed = promote_buffer(
            root, "vorota", keep_from=base - 15, keep_until=base + 30,
            segment_seconds=10, now=base + 120, pre_seconds=15)
        names = sorted(os.path.basename(p) for p in promoted)
        # сегменты, пересекающие [11:59:45, 12:00:30]
        self.assertEqual(names, ["115940.mp4", "115950.mp4", "120000.mp4",
                                 "120010.mp4", "120020.mp4", "120030.mp4"])
        self.assertTrue(removed)   # старое вне окна буфер почистил
        self.assertEqual(len(list_segments(root)), len(promoted))


class FakeProc:
    def __init__(self, code):
        self.code = code

    def poll(self):
        return self.code


class FakeBot:
    def __init__(self):
        self.texts = []
        self.videos = []
        self.photos = []

    def send_text(self, text):
        self.texts.append(text)
        return True

    def send_video(self, path, caption=""):
        self.videos.append((path, caption))
        return True

    def send_photo(self, path, caption=""):
        self.photos.append((path, caption))
        return True


class RecorderFixTest(unittest.TestCase):
    def test_day_dirs_today_and_tomorrow_before_midnight(self):
        root = tempfile.mkdtemp()
        now = time.mktime(time.strptime("2026-12-20 23:59:30",
                                        "%Y-%m-%d %H:%M:%S"))
        dirs = ensure_day_dirs(root, "vorota", now=now)
        self.assertEqual([os.path.basename(d) for d in dirs],
                         ["2026-12-20", "2026-12-21"])
        for d in dirs:
            self.assertTrue(os.path.isdir(d))
        # pattern() тоже гарантирует папки, в т.ч. в буфере motion
        buf = os.path.join(root, ".buffer")
        rec = CameraRecorder({"name": "vorota", "rtsp_url": "rtsp://x"},
                             root, 10, target_dir=buf)
        pattern = rec.pattern(now=now)
        self.assertTrue(pattern.endswith(
            os.path.join("vorota", "%Y-%m-%d", "%H%M%S.mp4")))
        self.assertTrue(os.path.isdir(os.path.join(buf, "vorota",
                                                   "2026-12-21")))
        self.assertTrue(rec.log_path.endswith(
            os.path.join("logs", "vorota-ffmpeg.log")))

    def test_restart_backoff_and_exit_accounting(self):
        self.assertEqual([restart_delay_seconds(n) for n in range(7)],
                         [5, 5, 10, 20, 40, 60, 60])
        root = tempfile.mkdtemp()
        rec = CameraRecorder({"name": "vorota", "rtsp_url": "rtsp://x"},
                             root, 10)
        # быстрое падение: пауза 5 с, учёт один раз
        rec.proc = FakeProc(254)
        rec.started_at = 1000
        rec._exit_reported = False
        self.assertEqual(rec.check_exit(now=1002), (254, 5, 1))
        self.assertIsNone(rec.check_exit(now=1003))
        self.assertFalse(rec.should_restart(now=1006))
        self.assertTrue(rec.should_restart(now=1007))
        # второе быстрое падение подряд: пауза выросла
        rec.proc = FakeProc(1)
        rec.started_at = 1007
        rec._exit_reported = False
        self.assertEqual(rec.check_exit(now=1008), (1, 10, 2))
        # долгая здоровая работа сбрасывает серию
        rec.proc = FakeProc(1)
        rec.started_at = 2000
        rec._exit_reported = False
        self.assertEqual(rec.check_exit(now=2200), (1, 5, 1))


class FrameSourceTest(unittest.TestCase):
    def test_frame_command_gray_rawvideo(self):
        cmd = frame_command("rtsp://cam/stream", 160, 90)
        self.assertIn("tcp", cmd)
        self.assertIn("scale=160:90,format=gray", cmd)
        self.assertIn("rawvideo", cmd)

    def test_synthetic_frames_motion_threshold_and_no_frame(self):
        size = 10 * 10
        still = bytes(size)
        one_pixel = bytes([255]) + bytes(size - 1)          # 1% < порога
        moved = bytes([255] * 11) + bytes(size - 11)        # +10% к прошлому
        frames = iter([still, still, one_pixel, moved, moved, None,
                       b"short"])
        src = FrameMotionSource({"name": "vorota", "rtsp_url": "rtsp://x"},
                                threshold=0.02, width=10, height=10,
                                grab_fn=lambda: next(frames))
        self.assertFalse(src.poll_once(now=0))    # первый кадр — база
        self.assertFalse(src.poll_once(now=2))    # ничего не изменилось
        self.assertFalse(src.poll_once(now=4))    # 1% ниже порога 2%
        self.assertTrue(src.poll_once(now=6))     # движение есть
        self.assertFalse(src.poll_once(now=8))    # хвост ведёт gate, не frame
        self.assertIsNone(src.poll_once(now=10))  # кадр не получился
        self.assertIsNone(src.poll_once(now=12))  # кадр не того размера

    def test_frame_cameras_selection(self):
        cfg = validate(base_cfg(cameras=[
            {"name": "a", "rtsp_url": "rtsp://x",
             "motion_sources": ["frame"]},
            {"name": "b", "rtsp_url": "rtsp://y",
             "motion_sources": ["node", "onvif"]},
            {"name": "c", "rtsp_url": "rtsp://z",
             "record_mode": "continuous", "motion_sources": ["frame"]},
            {"name": "d", "rtsp_url": "rtsp://w", "enabled": False,
             "motion_sources": ["frame"]},
        ]))
        self.assertEqual([c["name"] for c in frame_cameras(cfg, camera_mode)],
                         ["a"])

    def test_frame_event_uses_same_gate_and_alarm(self):
        cfg = validate(base_cfg(cameras=[
            {"name": "vorota", "rtsp_url": "rtsp://x",
             "motion_sources": ["frame"]}]))
        state = BaseState(cfg)
        state.gates["vorota"] = RecordingGate(
            allowed_sources=("frame",))
        bot = FakeBot()
        old_snapshot = main_mod.take_snapshot
        main_mod.take_snapshot = lambda cam, archive: None
        try:
            res = main_mod.handle_motion_event(
                cfg, state, bot, cfg["cameras"][0], "frame", now=1000)
        finally:
            main_mod.take_snapshot = old_snapshot
        self.assertTrue(res["started"] and res["alarm"])
        self.assertTrue(state.gates["vorota"].active)
        self.assertEqual(bot.texts, ["vorota: движение (frame)"])

    def test_frame_config_validation(self):
        with self.assertRaises(ConfigError):
            validate(base_cfg(frame_interval_seconds=0))
        with self.assertRaises(ConfigError):
            validate(base_cfg(cameras=[
                {"name": "a", "rtsp_url": "rtsp://x",
                 "frame_rtsp_url": "http://x"}]))


class ClipTest(unittest.TestCase):
    def make_segment(self, root, cam, day, name, mtime, size=100):
        path = os.path.join(root, cam, day, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(b"x" * size)
        os.utime(path, (mtime, mtime))
        return path

    def test_latest_closed_segment_skips_writing_empty_and_buffer(self):
        root = tempfile.mkdtemp()
        now = time.mktime(time.strptime("2026-12-20 12:00:00",
                                        "%Y-%m-%d %H:%M:%S"))
        old = self.make_segment(root, "vorota", "2026-12-20", "110000.mp4",
                                now - 3600)
        closed = self.make_segment(root, "vorota", "2026-12-20",
                                   "115000.mp4", now - 600)
        # самый свежий ещё пишется (mtime сейчас), следующий пустой,
        # буфер и чужая камера не считаются
        self.make_segment(root, "vorota", "2026-12-20", "115900.mp4", now)
        self.make_segment(root, "vorota", "2026-12-20", "115800.mp4",
                          now - 60, size=0)
        self.make_segment(root, ".buffer", "vorota", "115950.mp4", now - 60)
        self.make_segment(root, "dvor", "2026-12-20", "115950.mp4", now - 60)
        self.assertEqual(latest_closed_segment(root, "vorota", now=now),
                         closed)
        self.assertNotEqual(closed, old)
        self.assertIsNone(latest_closed_segment(root, "net-takoj", now=now))

    def test_clip_command_cuts_tail(self):
        cmd = clip_command("/a/120000.mp4", "/a/clip.mp4", 15)
        self.assertEqual(cmd[cmd.index("-sseof") + 1], "-15")
        self.assertEqual(cmd[cmd.index("-c") + 1], "copy")

    def test_make_clip_without_archive_is_honest(self):
        root = tempfile.mkdtemp()
        clip, reason = make_clip(root, "vorota", 15)
        self.assertIsNone(clip)
        self.assertIn("нет закрытых сегментов", reason)

    def test_handle_clip_limits_and_success(self):
        root = tempfile.mkdtemp()
        cfg = {"archive_dir": root, "clip_max_seconds": 60}
        cameras = [{"name": "vorota", "enabled": True}]
        bot = FakeBot()
        main_mod.handle_clip(cfg, bot, cameras, ["1", "999"])
        self.assertIn("максимум 60", bot.texts[-1])
        main_mod.handle_clip(cfg, bot, cameras, ["5", "15"])
        self.assertIn("камера — номер", bot.texts[-1])
        main_mod.handle_clip(cfg, bot, cameras, ["1", "15"])
        self.assertIn("нет закрытых сегментов", bot.texts[-1])
        # успех: подменяем вырезку, проверяем отправку и чистку файла
        clip_path = os.path.join(root, "clip.mp4")
        with open(clip_path, "wb") as f:
            f.write(b"x" * 100)
        segment = os.path.join(root, "vorota", "2026-12-20", "120000.mp4")
        old_make_clip = main_mod.make_clip
        main_mod.make_clip = lambda archive, name, seconds: (clip_path,
                                                             segment)
        try:
            main_mod.handle_clip(cfg, bot, cameras, ["1", "15"])
        finally:
            main_mod.make_clip = old_make_clip
        self.assertEqual(len(bot.videos), 1)
        self.assertIn("2026-12-20/120000.mp4", bot.videos[0][1])
        self.assertFalse(os.path.exists(clip_path))
