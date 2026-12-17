"""Тесты чистой логики opencv_hsv_tracker без камеры и без cv2.

Запуск: python3 -m unittest test_opencv_logic -v
"""
import unittest

from opencv_hsv_tracker import TrackState, choose_component, ema


class TestTrackState(unittest.TestCase):
    def test_acquire_needs_confirmation(self):
        s = TrackState(acquire_frames=2, lost_frames=3)
        self.assertEqual(s.update(True), TrackState.ACQUIRING)
        self.assertEqual(s.update(True), TrackState.TRACKING)

    def test_hysteresis_area(self):
        s = TrackState(min_area_acquire=500, min_area_keep=250)
        self.assertEqual(s.min_area, 500)
        s.update(True)
        s.update(True)
        self.assertEqual(s.min_area, 250)

    def test_lost_then_no_target(self):
        s = TrackState(acquire_frames=1, lost_frames=3)
        s.update(True)
        self.assertEqual(s.update(False), TrackState.TRACKING)
        self.assertEqual(s.update(False), TrackState.TRACKING)
        self.assertEqual(s.update(False), TrackState.LOST)
        self.assertEqual(s.update(False), TrackState.NO_TARGET)


class TestChoose(unittest.TestCase):
    def test_largest_without_center(self):
        comps = [{"area": 100, "cx": 0, "cy": 0},
                 {"area": 900, "cx": 500, "cy": 0}]
        self.assertEqual(choose_component(comps)["area"], 900)

    def test_gate_rejects_far_big(self):
        comps = [{"area": 300, "cx": 105, "cy": 100},
                 {"area": 5000, "cx": 600, "cy": 100}]
        chosen = choose_component(comps, last_center=(100, 100), gate_radius=120)
        self.assertEqual(chosen["area"], 300)

    def test_empty(self):
        self.assertIsNone(choose_component([]))


class TestEma(unittest.TestCase):
    def test_converges_with_lag(self):
        y = 0.0
        for _ in range(50):
            y = ema(y, 100.0, 0.3)
        self.assertAlmostEqual(y, 100.0, delta=0.1)


if __name__ == "__main__":
    unittest.main()
