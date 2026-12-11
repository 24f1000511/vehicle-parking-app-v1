import unittest

from parking_rules import parking_charge


class ParkingChargeTests(unittest.TestCase):
    def test_first_hour_is_the_minimum(self):
        for duration in (-1, 0, 25 * 60, 3600):
            with self.subTest(duration=duration):
                charge = parking_charge(duration, 30, premium=False)
                self.assertEqual(charge.total, 30)

    def test_regular_overtime_starts_after_eight_hours(self):
        self.assertEqual(parking_charge(8 * 3600, 30, premium=False).total, 240)
        self.assertEqual(parking_charge(8 * 3600 + 1, 30, premium=False).total, 340)
        self.assertEqual(parking_charge(32 * 3600, 30, premium=False).total, 340)
        self.assertEqual(parking_charge(32 * 3600 + 1, 30, premium=False).total, 440)

    def test_premium_cap_and_fines_are_separate(self):
        self.assertEqual(parking_charge(36 * 3600, 30, premium=True).total, 720)
        charge = parking_charge(36 * 3600 + 1, 30, premium=True)
        self.assertEqual(charge.fine, 500)
        self.assertEqual(charge.total, 1220)
