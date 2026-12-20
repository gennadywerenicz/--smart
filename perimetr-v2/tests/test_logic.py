import json
import os
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "base"))

from perimetr2.archive import (list_segments, promote_buffer, prune,
                               segment_path, segment_start_time)
from perimetr2.config import (ConfigError, gb_per_day,
                              gb_per_day_continuous, load_config, validate)
from perimetr2.motion import (MotionDetector, RecordingGate,
                              changed_fraction, parse_node_event,
                              parse_onvif_motion)
from perimetr2.recorder import record_command, snapshot_command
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
