import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pi5"))

from smart_headlight.control import Detection, HeadlightControl, choose_target
from smart_headlight.fake_detector import moving_target
from smart_headlight.g474_link import crc8, encode_command
from smart_headlight.kalman import BearingKalman
from smart_headlight.pid import PID


def det(tid=1, bx=2.0, dist=6.0, t=0.0):
    return Detection(tid, "armatura", bx, -3.0, dist, t)


class TestKalman(unittest.TestCase):
    def test_predicts_ahead(self):
        k = BearingKalman()
        for i in range(20):
            t = i * 0.033
            k.update(10.0 * t, t)          # пеленг растёт 10 град/с
        angle, rate = k.predict(20 * 0.033 + 0.1)
        self.assertAlmostEqual(rate, 10.0, delta=2.0)
        self.assertGreater(angle, 10.0 * 20 * 0.033)

    def test_smooths_noise(self):
        k = BearingKalman()
        vals = [0.0, 1.0, -1.0, 1.0, -1.0, 0.0]
        out = [k.update(v, i * 0.033) for i, v in enumerate(vals)]
        self.assertLess(abs(out[-1]), 1.0)


class TestPID(unittest.TestCase):
    def test_saturation(self):
        p = PID()
        self.assertLessEqual(abs(p.compute(1000.0, 0.0)), 8.0)
        self.assertLessEqual(abs(p.compute(1000.0, 0.033)), 8.0)


class TestControl(unittest.TestCase):
    def test_tracks_moving_target(self):
        ctl = HeadlightControl()
        cmd = None
        t = 0.0
        while t < 1.5:
            cmd = ctl.step(moving_target(t), now=t)
            t += 1 / 30
        self.assertEqual(cmd.state, "track")
        self.assertTrue(cmd.beam_on)
        self.assertGreater(cmd.angle_x_deg, 0.0)

    def test_no_target_beam_off_center(self):
        ctl = HeadlightControl()
        cmd = ctl.step([], now=0.0)
        self.assertFalse(cmd.beam_on)
        self.assertEqual((cmd.angle_x_deg, cmd.angle_y_deg), (0.0, 0.0))

    def test_stale_frame_rejected(self):
        ctl = HeadlightControl()
        cmd = ctl.step([det(t=0.0)], now=1.0)   # кадр секундой давности
        self.assertEqual(cmd.state, "stale")
        self.assertFalse(cmd.beam_on)

    def test_lost_then_center(self):
        ctl = HeadlightControl()
        ctl.step([det(t=0.0)], now=0.0)
        cmd = ctl.step([], now=0.1)             # короткая потеря
        self.assertEqual(cmd.state, "lost")
        cmd = ctl.step([], now=1.0)             # долгая потеря
        self.assertEqual(cmd.state, "no_target")
        self.assertFalse(cmd.beam_on)

    def test_choose_target_corridor_and_nearest(self):
        far = det(tid=1, bx=1.0, dist=10.0)
        near = det(tid=2, bx=5.0, dist=4.0)
        outside = det(tid=3, bx=30.0, dist=2.0)
        self.assertEqual(choose_target([far, near, outside], None).track_id, 2)
        self.assertEqual(choose_target([far, near], 1).track_id, 1)  # держим трек

    def test_beam_y_not_above_limit(self):
        ctl = HeadlightControl()
        d = det(t=0.0)
        d.bearing_y_deg = 20.0
        cmd = None
        for i in range(30):
            d.t_frame = i / 30
            cmd = ctl.step([d], now=i / 30)
        self.assertLessEqual(cmd.angle_y_deg, 2.0)


class TestProtocol(unittest.TestCase):
    def test_encode_crc(self):
        msg = encode_command(7, 5.0, -2.0, True).decode()
        body, crc = msg.strip().split("*")
        self.assertEqual(body, "T 7 5000 -2000 1")
        self.assertEqual(int(crc, 16), crc8(body.encode()))


if __name__ == "__main__":
    unittest.main()


class TestDetectorAdapter(unittest.TestCase):
    def test_boxes_to_detections(self):
        from smart_headlight.detector_adapter import boxes_to_detections
        boxes = [
            {"label": "armatura", "conf": 0.9, "x1": 600, "y1": 300,
             "x2": 680, "y2": 420, "track_id": 3},
            {"label": "neizvestno", "conf": 0.99, "x1": 0, "y1": 0,
             "x2": 10, "y2": 10, "track_id": 4},
            {"label": "luke", "conf": 0.1, "x1": 0, "y1": 0,
             "x2": 10, "y2": 10, "track_id": 5},
        ]
        out = boxes_to_detections(boxes, t_frame=1.0)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0].track_id, 3)
        self.assertAlmostEqual(out[0].bearing_x_deg, 0.0, delta=0.1)

    def test_missing_weights_is_error_not_empty(self):
        from smart_headlight.detector_adapter import (
            DetectorUnavailable, PiDetector)
        with self.assertRaises(DetectorUnavailable):
            PiDetector(model_path="/nonexistent/model.pt").load()
