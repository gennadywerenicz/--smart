#!/usr/bin/env python3
import os
import tempfile
import unittest

import pid_sim as sim


class PlantTest(unittest.TestCase):
    def test_ambient_offset_and_steady_state(self):
        plant = sim.Plant(ambient=20.0, gain=0.08, tau=60.0, delay=0.0)
        plant.reset()
        for _ in range(4000):
            plant.step(437.5, 0.5)
        self.assertAlmostEqual(plant.pv, 55.0, delta=0.01)

    def test_delay_holds_output(self):
        plant = sim.Plant(delay=5.0)
        plant.reset()
        for _ in range(10):  # 5 c: задержанный выход ещё не дошёл
            plant.step(1000.0, 0.5)
        self.assertAlmostEqual(plant.pv, 20.0, places=9)
        plant.step(1000.0, 0.5)
        self.assertGreater(plant.pv, 20.0)


class PidTest(unittest.TestCase):
    def test_anti_windup_reduces_overshoot(self):
        kw = dict(measure=sim.Measure(noise_sigma=0.05, outlier_prob=0.002, seed=3))
        aw = sim.metrics(sim.simulate(sim.Pid(kp=55, ti=30, td=7), **kw))
        no_aw = sim.metrics(sim.simulate(
            sim.Pid(kp=55, ti=30, td=7, anti_windup="none"), **kw))
        self.assertLess(aw["overshoot_c"], no_aw["overshoot_c"] - 3.0)

    def test_median_rejects_single_outlier(self):
        m = sim.Measure(filter_kind="median3")
        values = [m.step(50.0)[1], m.step(53.0)[1], m.step(50.0)[1]]
        self.assertEqual(values[-1], 50.0)


class AutotuneAndLogTest(unittest.TestCase):
    def test_relay_autotune_gains(self):
        result = sim.relay_autotune()
        self.assertGreater(result["tu_s"], 20.0)
        self.assertGreater(result["amplitude_c"], 0.5)
        self.assertLess(result["gains"]["tl"]["kp"], result["gains"]["zn"]["kp"])
        rows = sim.simulate(sim.Pid(**result["gains"]["tl"]))
        self.assertLess(sim.metrics(rows)["overshoot_c"], 1.0)

    def test_csv_roundtrip_and_diagnosis(self):
        rows = sim.simulate(sim.PRESETS["pid_no_aw"](),
                            measure=sim.Measure(noise_sigma=0.05,
                                                outlier_prob=0.002, seed=3))
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "log.csv")
            sim.write_csv(rows, path)
            loaded = sim.read_csv(path)
        m = sim.metrics(loaded)
        self.assertGreater(m["overshoot_c"], 5.0)
        self.assertTrue(any("перелёт" in h for h in sim.diagnose(loaded, m)))

    def test_metrics_rejects_non_monotonic_time(self):
        rows = [{"t_s": 1.0, "sp_c": 1, "pv_c": 0, "u_permille": 0, "saturated": 0},
                {"t_s": 1.0, "sp_c": 1, "pv_c": 0, "u_permille": 0, "saturated": 0}]
        with self.assertRaises(ValueError):
            sim.metrics(rows)


if __name__ == "__main__":
    unittest.main(verbosity=2)
