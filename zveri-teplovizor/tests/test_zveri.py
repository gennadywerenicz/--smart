"""Тесты без железа: геометрия, детектор, трекер, сигнал."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from zveri import geometry, simulator
from zveri.alert import make_alert
from zveri.config import Config
from zveri.detector import detect
from zveri.tracker import Tracker


class GeometryTest(unittest.TestCase):
    def setUp(self):
        self.cfg = Config()

    def test_deer_pixels_at_80m(self):
        w, h = geometry.animal_px(self.cfg, 80, 1.5, 1.2)
        self.assertAlmostEqual(w, 6.6, delta=0.6)
        self.assertAlmostEqual(h, 5.3, delta=0.6)

    def test_moose_bigger_than_deer(self):
        deer = geometry.animal_px(self.cfg, 100, 1.5, 1.2)
        moose = geometry.animal_px(self.cfg, 100, 2.5, 2.0)
        self.assertGreater(moose[0] * moose[1], 2.5 * deer[0] * deer[1])

    def test_sector_left_center_right(self):
        cfg = self.cfg
        self.assertEqual(geometry.sector(cfg, cfg.width_px * 0.15), "left")
        self.assertEqual(geometry.sector(cfg, cfg.width_px * 0.50), "center")
        self.assertEqual(geometry.sector(cfg, cfg.width_px * 0.85), "right")

    def test_ttc_and_braking(self):
        self.assertAlmostEqual(geometry.ttc_s(80, 80), 3.6, delta=0.1)
        # Остановка фуры с 80 км/ч длиннее 80 м: система не тормоз.
        self.assertGreater(geometry.braking_distance_m(80), 80)

    def test_est_distance_roundtrip(self):
        _, h_px = geometry.animal_px(self.cfg, 60, 1.5, 1.2)
        self.assertAlmostEqual(geometry.est_distance_m(self.cfg, h_px), 60, delta=3)


class DetectorTest(unittest.TestCase):
    def setUp(self):
        self.cfg = Config()

    def test_empty_frame_no_blobs(self):
        frame = simulator.empty_frame(self.cfg)
        self.assertEqual(detect(frame, self.cfg), [])

    def test_warm_spot_found(self):
        cfg = self.cfg
        frame = simulator.empty_frame(cfg)
        w, h = geometry.animal_px(cfg, 50, 1.5, 1.2)
        simulator.draw_ellipse(frame, 90, cfg.height_px * 0.52, w, h, 22.0)
        blobs = detect(frame, cfg)
        self.assertEqual(len(blobs), 1)
        self.assertAlmostEqual(blobs[0].cx, 90, delta=2)

    def test_cold_spot_ignored(self):
        cfg = self.cfg
        frame = simulator.empty_frame(cfg)
        simulator.draw_ellipse(frame, 128, 100, 12, 10, -20.0)
        self.assertEqual(detect(frame, cfg), [])


class TrackerAlertTest(unittest.TestCase):
    def setUp(self):
        self.cfg = Config()

    def _run_frames(self, draw, frames=12):
        cfg = self.cfg
        tracker = Tracker(cfg)
        alarming = []
        for i in range(frames):
            frame = simulator.empty_frame(cfg)
            draw(frame, i)
            alarming = tracker.update(detect(frame, cfg), i / cfg.fps)
        return alarming

    def test_crossing_deer_alarms_left_then_center(self):
        cfg = self.cfg
        w, h = geometry.animal_px(cfg, 60, 1.5, 1.2)
        # Зверь идёт слева к центру: cx растёт на 2 px/кадр.
        alarming = self._run_frames(
            lambda f, i: simulator.draw_ellipse(
                f, 60 + 2 * i, cfg.height_px * 0.52, w, h, 22.0))
        self.assertTrue(alarming)
        alert = make_alert(cfg, alarming[0], speed_kmh=80)
        self.assertIsNotNone(alert)
        self.assertIn(alert.sector, ("left", "center"))

    def test_static_warm_sign_no_alarm(self):
        cfg = self.cfg
        alarming = self._run_frames(
            lambda f, i: simulator.draw_rect(
                f, cfg.width_px * 0.85, cfg.height_px * 0.40, 6, 10, 15.0))
        self.assertEqual(alarming, [])

    def test_frozen_deer_alarms_by_growth(self):
        cfg = self.cfg
        # Замёрший зверь в центре: пятно только растёт, мы приближаемся.
        def draw(f, i):
            dist = 90 - 2.2 * i  # сближение ~55 м/с в кадрах теста, ускорено
            w, h = geometry.animal_px(cfg, max(dist, 20), 1.5, 1.2)
            simulator.draw_ellipse(f, cfg.width_px / 2, cfg.height_px * 0.52,
                                   w, h, 22.0)
        alarming = self._run_frames(draw, frames=14)
        self.assertTrue(alarming)

    def test_single_frame_no_alarm(self):
        cfg = self.cfg
        tracker = Tracker(cfg)
        frame = simulator.empty_frame(cfg)
        w, h = geometry.animal_px(cfg, 50, 1.5, 1.2)
        simulator.draw_ellipse(frame, 100, cfg.height_px * 0.52, w, h, 22.0)
        self.assertEqual(tracker.update(detect(frame, cfg), 0.0), [])

    def test_beep_faster_when_closer(self):
        cfg = self.cfg
        w, h = geometry.animal_px(cfg, 60, 1.5, 1.2)
        alarming = self._run_frames(
            lambda f, i: simulator.draw_ellipse(
                f, 60 + 2 * i, cfg.height_px * 0.52, w, h, 22.0))
        slow = make_alert(cfg, alarming[0], speed_kmh=30)
        fast = make_alert(cfg, alarming[0], speed_kmh=90)
        self.assertLess(fast.beep_period_s, slow.beep_period_s)


if __name__ == "__main__":
    unittest.main()
