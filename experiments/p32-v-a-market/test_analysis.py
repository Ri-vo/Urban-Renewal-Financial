import unittest
from fractions import Fraction
from analyze import quantile
from datetime import date
from selection import select

class ArithmeticTests(unittest.TestCase):
    def test_linear_quartiles(self):
        self.assertEqual(quantile([1, 2, 3, 4], .25), 1.75)
        self.assertEqual(quantile([1, 2, 3, 4], .75), 3.25)

    def test_independent_won_per_m2(self):
        self.assertEqual(Fraction(93000 * 10000, 1) / Fraction('84.9416'), Fraction(1162500000000, 106177))

    def test_explicit_fallback_missing_location_and_asof(self):
        base = dict(date=date(2026, 6, 1), property_type='apartment', area=84, year=2005, district='11530')
        rows = [dict(base, coordinates=(37.0, 127.0)), dict(base, coordinates=None),
                dict(base, coordinates=(37.0, 127.0), cancelled=True),
                dict(base, coordinates=(37.0, 127.0), correction_unknown=True),
                dict(base, coordinates=(37.0, 127.0), date=date(2026, 7, 1))]
        args = dict(asof=date(2026, 6, 30), snapshot_date=date(2026, 6, 30), start=date(2026, 1, 1), district='11530',
                    area_min=59, area_max=85, year_min=2000, year_max=2026, property_type='apartment')
        self.assertEqual(len(select(rows, mode='radius', center=(37, 127), radius_m=100, **args)[0]), 1)
        self.assertEqual(len(select(rows, mode='district', **args)[0]), 2)
        with self.assertRaises(ValueError):
            select(rows, mode='district', **{**args, 'snapshot_date': date(2026, 7, 1)})

if __name__ == '__main__':
    unittest.main()
