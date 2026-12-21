#!/usr/bin/env python3
"""Тесты energy_calc: python3 -m unittest test_energy_calc -v  (из папки examples)"""
import unittest
import energy_calc as calc


class TestCalc(unittest.TestCase):
    def test_selftest(self):
        self.assertEqual(calc.selftest(), 0)

    def test_reference_value(self):
        self.assertAlmostEqual(calc.battery_usable_kwh(48,100,0.8,0.92), 3.5328, places=6)


if __name__ == "__main__":
    unittest.main()
