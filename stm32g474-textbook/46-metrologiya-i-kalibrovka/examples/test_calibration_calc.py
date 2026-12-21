#!/usr/bin/env python3
"""Тесты calibration_calc: python3 -m unittest test_calibration_calc -v  (из папки examples)"""
import unittest
import calibration_calc as calc


class TestCalc(unittest.TestCase):
    def test_selftest(self):
        self.assertEqual(calc.selftest(), 0)

    def test_reference_value(self):
        self.assertAlmostEqual(calc.rss([3,4]), 5.0, places=6)


if __name__ == "__main__":
    unittest.main()
