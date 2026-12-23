import datetime as dt
import unittest

from appealclock.holidays import (
    add_business_days,
    add_calendar_days,
    business_days_between,
    holiday_set,
    is_business_day,
    us_federal_holidays,
)


class FederalHolidayTests(unittest.TestCase):
    def test_eleven_holidays_in_2026(self):
        self.assertEqual(len(us_federal_holidays(2026)), 11)

    def test_floating_holidays(self):
        days = set(us_federal_holidays(2026))
        self.assertIn(dt.date(2026, 1, 19), days)   # MLK, 3rd Monday
        self.assertIn(dt.date(2026, 2, 16), days)   # Washington, 3rd Monday
        self.assertIn(dt.date(2026, 5, 25), days)   # Memorial, last Monday
        self.assertIn(dt.date(2026, 9, 7), days)    # Labor, 1st Monday
        self.assertIn(dt.date(2026, 10, 12), days)  # Columbus, 2nd Monday
        self.assertIn(dt.date(2026, 11, 26), days)  # Thanksgiving, 4th Thursday

    def test_saturday_holiday_observed_friday(self):
        # 4 July 2026 is a Saturday, so the observed holiday is Friday 3 July.
        self.assertIn(dt.date(2026, 7, 3), us_federal_holidays(2026))
        self.assertNotIn(dt.date(2026, 7, 4), us_federal_holidays(2026))

    def test_sunday_holiday_observed_monday(self):
        # 1 January 2023 was a Sunday.
        self.assertIn(dt.date(2023, 1, 2), us_federal_holidays(2023))

    def test_christmas_2026_is_a_friday(self):
        self.assertIn(dt.date(2026, 12, 25), us_federal_holidays(2026))

    def test_all_holidays_are_weekdays(self):
        for day in us_federal_holidays(2027):
            self.assertLess(day.weekday(), 5, day)

    def test_holiday_set_spans_years(self):
        days = holiday_set([2026, 2027])
        self.assertIn(dt.date(2026, 12, 25), days)
        self.assertIn(dt.date(2027, 11, 25), days)  # Thanksgiving 2027

    def test_christmas_2027_observed_on_the_24th(self):
        # 25 Dec 2027 is a Saturday, so federal observance moves to Friday.
        self.assertIn(dt.date(2027, 12, 24), us_federal_holidays(2027))
        self.assertNotIn(dt.date(2027, 12, 25), us_federal_holidays(2027))


class BusinessDayTests(unittest.TestCase):
    def setUp(self):
        self.holidays = holiday_set([2026])

    def test_weekend_is_not_a_business_day(self):
        self.assertFalse(is_business_day(dt.date(2026, 12, 19), self.holidays))
        self.assertTrue(is_business_day(dt.date(2026, 12, 18), self.holidays))

    def test_holiday_is_not_a_business_day(self):
        self.assertFalse(is_business_day(dt.date(2026, 12, 25), self.holidays))

    def test_add_business_days_over_a_weekend(self):
        self.assertEqual(
            add_business_days(dt.date(2026, 12, 18), 1, self.holidays), dt.date(2026, 12, 21)
        )

    def test_add_business_days_skips_christmas(self):
        # 24 Dec 2026 is a Thursday; 25 Dec is a holiday, then a weekend.
        self.assertEqual(
            add_business_days(dt.date(2026, 12, 24), 1, self.holidays), dt.date(2026, 12, 28)
        )

    def test_five_business_days_from_friday(self):
        self.assertEqual(
            add_business_days(dt.date(2026, 12, 18), 5, self.holidays), dt.date(2026, 12, 28)
        )

    def test_zero_business_days_is_the_anchor(self):
        self.assertEqual(
            add_business_days(dt.date(2026, 12, 20), 0, self.holidays), dt.date(2026, 12, 20)
        )

    def test_negative_business_days_rejected(self):
        with self.assertRaises(ValueError):
            add_business_days(dt.date(2026, 12, 20), -1, self.holidays)

    def test_add_calendar_days(self):
        self.assertEqual(add_calendar_days(dt.date(2026, 12, 20), 30), dt.date(2027, 1, 19))

    def test_business_days_between_a_week(self):
        self.assertEqual(
            business_days_between(dt.date(2026, 12, 14), dt.date(2026, 12, 21), self.holidays), 5
        )

    def test_business_days_between_is_zero_for_same_day(self):
        self.assertEqual(
            business_days_between(dt.date(2026, 12, 14), dt.date(2026, 12, 14), self.holidays), 0
        )

    def test_business_days_between_backwards(self):
        self.assertEqual(
            business_days_between(dt.date(2026, 12, 21), dt.date(2026, 12, 14), self.holidays), -5
        )

    def test_business_days_between_skips_holiday(self):
        self.assertEqual(
            business_days_between(dt.date(2026, 12, 24), dt.date(2026, 12, 29), self.holidays), 2
        )


if __name__ == "__main__":
    unittest.main()
