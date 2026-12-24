import unittest
from datetime import date, datetime, timezone

from dags.billing import MOSCOW, billing_month


class BillingMonthTest(unittest.TestCase):
    def test_month_comes_from_the_interval_start(self):
        start = datetime(2023, 11, 11, 3, tzinfo=MOSCOW)
        self.assertEqual(date(2023, 11, 1), billing_month(start))

    def test_year_boundary_in_moscow(self):
        start = datetime(2023, 12, 31, 21, tzinfo=timezone.utc)
        self.assertEqual(date(2024, 1, 1), billing_month(start))

    def test_leap_day(self):
        start = datetime(2024, 2, 29, 12, tzinfo=timezone.utc)
        self.assertEqual(date(2024, 2, 1), billing_month(start))
