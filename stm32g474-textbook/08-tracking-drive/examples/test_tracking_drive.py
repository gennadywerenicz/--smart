"""Тесты обобщённого следящего привода. Запуск: python3 -m unittest."""
import unittest

from g474_link import crc8, encode_command
from kalman import BearingKalman
from pid import PID
from tracker import Detection, TrackingDrive, choose_target


class TestProtocol(unittest.TestCase):
    def test_crc8_known_vector(self):
        # CRC-8/SMBUS от "123456789" равен 0xF4.
        self.assertEqual(crc8(b"123456789"), 0xF4)

    def test_encode_absolute_millidegrees(self):
        msg = encode_command(7, 5.775, -3.588, True)
        body = b"T 7 5775 -3588 1"
        self.assertEqual(msg, body + b"*%02X\n" % crc8(body))

    def test_encode_aux_off(self):
        msg = encode_command(1, 0.0, 0.0, False)
        self.assertTrue(msg.startswith(b"T 1 0 0 0*"))


class TestKalman(unittest.TestCase):
    def test_tracks_constant_rate(self):
        k = BearingKalman()
        for i in range(30):
            k.update(2.0 * i * 0.04, i * 0.04)   # 2 град/с
        angle, rate = k.predict(30 * 0.04)
        self.assertAlmostEqual(rate, 2.0, delta=0.3)
        self.assertAlmostEqual(angle, 2.0 * 30 * 0.04, delta=0.3)

    def test_predict_before_update_is_none(self):
        self.assertIsNone(BearingKalman().predict(1.0))


class TestPid(unittest.TestCase):
    def test_output_limited(self):
        pid = PID(out_limit_deg=8.0)
        self.assertLessEqual(abs(pid.compute(100.0, 0.0)), 8.0)
        self.assertLessEqual(abs(pid.compute(100.0, 0.04)), 8.0)


class TestTracker(unittest.TestCase):
    def test_no_target_centers_and_aux_off(self):
        cmd = TrackingDrive().step([], now=10.0)
        self.assertEqual((cmd.angle_x_deg, cmd.angle_y_deg, cmd.aux_on),
                         (0.0, 0.0, False))
        self.assertEqual(cmd.state, "no_target")

    def test_stale_frame_rejected(self):
        drive = TrackingDrive()
        det = Detection(1, 5.0, 0.0, 3.0, t_frame=9.0)
        cmd = drive.step([det], now=10.0)   # кадр старше 0,20 с
        self.assertEqual(cmd.state, "stale")
        self.assertFalse(cmd.aux_on)

    def test_track_moves_toward_bearing(self):
        drive = TrackingDrive()
        cmd = None
        for i in range(20):
            det = Detection(1, 8.25, -5.125, 3.0, t_frame=i * 0.04)
            cmd = drive.step([det], now=i * 0.04)
        self.assertEqual(cmd.state, "track")
        self.assertTrue(cmd.aux_on)
        self.assertAlmostEqual(cmd.angle_x_deg, 8.25, delta=1.0)
        self.assertAlmostEqual(cmd.angle_y_deg, -5.125, delta=1.0)

    def test_choose_target_keeps_current_track(self):
        dets = [Detection(2, 0.0, 0.0, 1.0, 0.0),
                Detection(1, 10.0, 0.0, 5.0, 0.0)]
        self.assertEqual(choose_target(dets, current_id=1).track_id, 1)
        self.assertEqual(choose_target(dets, current_id=None).track_id, 2)


if __name__ == "__main__":
    unittest.main()
