import unittest

from lot_rules import desired_floors, parse_lot_details, plan_existing_spots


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

    def test_growth_keeps_protected_spots_and_makes_room(self):
        existing = [(1, 1, False), (2, 1, False), (3, 2, True)]
        plan = plan_existing_spots(5, 3, existing)
        self.assertEqual(plan[3], 2)
        self.assertEqual(set(plan), {1, 2, 3, 4, 5})
        self.assertEqual(set(plan.values()), {1, 2, 3})

    def test_shrink_removes_unused_numbers_before_historic_ones(self):
        existing = [(1, 1, False), (2, 1, False), (3, 1, True)]
        self.assertEqual(plan_existing_spots(2, 1, existing), {1: 1, 3: 1})

    def test_protected_spot_stays_on_a_surviving_floor(self):
        with self.assertRaises(ValueError):
            plan_existing_spots(3, 1, [(1, 2, True)])

    def test_resize_keeps_at_least_one_space_on_every_floor(self):
        protected = [(1, 1, True), (2, 1, True)]
        with self.assertRaises(ValueError):
            plan_existing_spots(2, 2, protected)
        self.assertEqual(set(plan_existing_spots(3, 2, protected).values()), {1, 2})
