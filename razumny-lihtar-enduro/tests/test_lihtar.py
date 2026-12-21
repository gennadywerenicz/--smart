"""Тесты без железа: python3 -m unittest discover -s tests -v"""
import math
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lihtar import Config, Controller, detect
from lihtar.geometry import (beam_parallax_range_m, candela_for_lux,
                             flex_angle_deg, focal_px, ground_range_m,
                             object_px, plate_dot_offset_mm,
                             ttc_from_expansion)
from lihtar.kalman import BearingKalman
from lihtar.pid import PID
from lihtar.protocol import decode, encode
from lihtar.simulator import make_frame


class TestGeometry(unittest.TestCase):
    def test_focal_and_object_px(self):
        self.assertAlmostEqual(focal_px(4608, 66), 3548, delta=2)
        # Камень 0.30 м на 15 м в кадре детектора f=1774: 35.5 px
        self.assertAlmostEqual(object_px(1774, 0.30, 15), 35.5, delta=0.2)
        # Арматура 12 мм на 15 м: 1.4 px — честно не обещаем
        self.assertLess(object_px(1774, 0.012, 15), 2.0)

    def test_plate_pair_same_ray(self):
        ra = plate_dot_offset_mm(9.0, 0.180)
        rb = plate_dot_offset_mm(9.0, 0.320)
        self.assertAlmostEqual(rb / ra, 0.320 / 0.180, places=6)
        self.assertAlmostEqual(flex_angle_deg(1.0, 0.180, 0.320), 0.14, delta=0.01)

    def test_ranges_and_light(self):
        self.assertAlmostEqual(ground_range_m(1.1, math.degrees(math.atan2(1.1, 15))), 15, delta=0.1)
        self.assertAlmostEqual(beam_parallax_range_m(0.12, math.degrees(0.12 / 10)), 10, delta=0.2)
        self.assertAlmostEqual(ttc_from_expansion(40, 20), 2.0)
        self.assertEqual(candela_for_lux(5, 15), 1125)


class TestDetector(unittest.TestCase):
    def test_finds_approaching_rock_15m(self):
        cfg = Config()
        f1 = make_frame(cfg, range_m=16.0, seed=1)
        f2 = make_frame(cfg, range_m=15.0, seed=2)
        det = detect(f1, f2, cfg)
        self.assertIsNotNone(det)
        self.assertAlmostEqual(det.bearing_x_deg, 2.0, delta=1.5)

    def test_no_obstacle_no_detection(self):
        cfg = Config()
        f1 = make_frame(cfg, range_m=15.0, contrast=0, seed=3)
        f2 = make_frame(cfg, range_m=15.0, contrast=0, seed=4)
        self.assertIsNone(detect(f1, f2, cfg))


class TestKalmanPid(unittest.TestCase):
    def test_kalman_cuts_vibration_jitter(self):
        rng = np.random.default_rng(7)
        raw, filt = [], []
        kf = BearingKalman(process_noise=6.0)
        for i in range(300):
            t = i / 30.0
            true = 2.0 + 0.4 * t
            meas = true + 1.2 * math.sin(2 * math.pi * 9 * t) + rng.normal(0, 0.2)
            kf.update(meas, t, meas_sigma_deg=0.9)
            pred, _ = kf.predict(t)
            if i > 60:
                raw.append(meas - true)
                filt.append(pred - true)
        self.assertLess(np.std(filt), 0.55 * np.std(raw))

    def test_kalman_rejects_outlier(self):
        kf = BearingKalman()
        for i in range(20):
            kf.update(1.0, i / 30.0, 0.3)
        self.assertFalse(kf.update(25.0, 20 / 30.0, 0.3))

    def test_pid_settles_first_order_servo(self):
        pid = PID(kp=0.85, ki=0.10, kd=0.015, out_limit_deg=6.0)
        pos, target = 0.0, 5.0
        for i in range(240):
            t = i / 60.0
            cmd = pos + pid.compute(target - pos, t)
            pos += (cmd - pos) * 0.18   # инерция серво, грубая модель
        self.assertAlmostEqual(pos, target, delta=0.35)


class TestController(unittest.TestCase):
    def _det(self, cfg, bx=2.0, area=900):
        from lihtar.detector import Detection
        return Detection(700, 450, 30, 50, area, 1.0, bx, -2.0)

    def test_track_then_failsafe_beam_off(self):
        cfg = Config()
        ctl = Controller(cfg)
        cmd = None
        for i in range(10):
            cmd = ctl.update(self._det(cfg), i / 30.0)
        self.assertEqual(cmd["state"], "track")
        self.assertTrue(cmd["beam_on"])
        for i in range(10, 40):   # цель пропала дольше hold_s
            cmd = ctl.update(None, i / 30.0)
        self.assertEqual(cmd["state"], "search")
        self.assertFalse(cmd["beam_on"])

    def test_servo_limits(self):
        cfg = Config()
        ctl = Controller(cfg)
        cmd = None
        for i in range(30):
            cmd = ctl.update(self._det(cfg, bx=40.0), i / 30.0)
        self.assertLessEqual(cmd["servo_x_deg"], cfg.servo_x_limit_deg)
        self.assertLessEqual(cmd["servo_y_deg"], cfg.servo_y_max_deg)


class TestProtocol(unittest.TestCase):
    def test_roundtrip_and_crc(self):
        frame = encode(7, 3.25, -1.50, True)
        got = decode(frame)
        self.assertEqual(got["seq"], 7)
        self.assertAlmostEqual(got["servo_x_deg"], 3.25)
        self.assertTrue(got["beam_on"])
        bad = bytearray(frame)
        bad[5] ^= 1
        self.assertIsNone(decode(bytes(bad)))


if __name__ == "__main__":
    unittest.main()
