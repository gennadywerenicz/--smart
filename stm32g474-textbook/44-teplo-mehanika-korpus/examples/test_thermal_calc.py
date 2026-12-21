#!/usr/bin/env python3
"""Тесты thermal_calc: python3 -m unittest test_thermal_calc -v  (из папки examples)"""
import unittest
import thermal_calc as calc


class TestCalc(unittest.TestCase):
    def test_selftest(self):
        self.assertEqual(calc.selftest(), 0)

    def test_reference_value(self):
        self.assertAlmostEqual(calc.junction_temp(12,55,1.0,0.3,3.0), 106.6, places=6)


if __name__ == "__main__":
    unittest.main()
