import unittest

from stm32_calc import (
    acs712_20a_voltage,
    adc_code,
    dead_time_ns,
    dtg_decode_ticks,
    iwdg_timeout_s,
    pll_g474,
    pwm,
)


class TestStm32Calc(unittest.TestCase):
    def test_pll_170_from_hsi(self):
        result = pll_g474(16_000_000, m=4, n=85, r=2)
        self.assertEqual(result["pll_in_hz"], 4_000_000)
        self.assertEqual(result["vco_hz"], 340_000_000)
        self.assertEqual(result["sysclk_hz"], 170_000_000)

    def test_pll_rejects_source_shortcut(self):
        # Исходник: 8 МГц * 21. Как конфигурация G474 это не 168 МГц:
        # при M=1, N=21, R=2 SYSCLK равен 84 МГц.
        result = pll_g474(8_000_000, m=1, n=21, r=2)
        self.assertEqual(result["sysclk_hz"], 84_000_000)
        with self.assertRaises(ValueError):
            pll_g474(24_000_000, m=1, n=7, r=2)

    def test_pwm_uses_plus_one(self):
        exact = pwm(170_000_000, psc=169, arr=999, ccr=500)
        self.assertAlmostEqual(exact["pwm_hz"], 1000.0)
        self.assertAlmostEqual(exact["duty"], 0.5)

        source = pwm(170_000_000, psc=169, arr=1000, ccr=500)
        self.assertAlmostEqual(source["pwm_hz"], 999.000999, places=6)
        self.assertAlmostEqual(source["duty"], 0.4995005, places=7)

    def test_pwm_20khz(self):
        result = pwm(170_000_000, psc=0, arr=8499, ccr=4250)
        self.assertAlmostEqual(result["pwm_hz"], 20_000.0)
        self.assertAlmostEqual(result["duty"], 0.5)

    def test_dead_time_dtg_is_nonlinear(self):
        self.assertEqual(dtg_decode_ticks(85), 85)
        self.assertEqual(dtg_decode_ticks(149), 170)
        self.assertEqual(dtg_decode_ticks(170), 212)
        self.assertAlmostEqual(dead_time_ns(170_000_000, 85), 500.0)
        self.assertAlmostEqual(dead_time_ns(170_000_000, 149), 1000.0)
        self.assertAlmostEqual(dead_time_ns(170_000_000, 170), 1247.0588, places=4)

    def test_adc_and_acs712(self):
        self.assertAlmostEqual(adc_code(2.88), 3573.818, places=3)
        self.assertAlmostEqual(adc_code(2.5), 3102.273, places=3)
        self.assertAlmostEqual(acs712_20a_voltage(0), 2.5)
        self.assertAlmostEqual(acs712_20a_voltage(10), 3.5)
        self.assertAlmostEqual(acs712_20a_voltage(20), 4.5)
        self.assertAlmostEqual(acs712_20a_voltage(-20), 0.5)

    def test_iwdg_uses_reload_plus_one(self):
        self.assertAlmostEqual(iwdg_timeout_s(64, 1000), 2.002)


if __name__ == "__main__":
    unittest.main()
