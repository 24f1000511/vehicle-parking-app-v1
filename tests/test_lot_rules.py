import unittest

from lot_rules import desired_floors, parse_lot_details


class LotRulesTests(unittest.TestCase):
    def setUp(self):
        self.details = dict(prime_location_name=' Forum  ', address=' Main Road ',
                            pin_code='560001', price='35.25', max_spots='7', num_floors='3')

    def test_valid_fields_are_normalized(self):
        parsed = parse_lot_details(self.details)
        self.assertEqual((parsed['prime_location_name'], parsed['price']), ('Forum', 35.25))
        self.assertFalse(parsed['premium'])

    def test_invalid_rates_and_impossible_floor_counts(self):
        for overrides in (
            {'price': 'NaN'}, {'price': 'Infinity'}, {'price': '-1'}, {'price': '5.005'},
            {'num_floors': '8'}, {'max_spots': '0'}, {'pin_code': '12x456'},
        ):
            with self.subTest(overrides=overrides), self.assertRaises(ValueError):
                parse_lot_details({**self.details, **overrides})

    def test_floor_distribution_covers_every_number(self):
        self.assertEqual(desired_floors(7, 3), {1: 1, 2: 1, 3: 1, 4: 2, 5: 2, 6: 3, 7: 3})
