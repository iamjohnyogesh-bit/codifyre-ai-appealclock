"""US federal holidays and business-day arithmetic.

Appeal windows are often written in business days, so a deadline calculator
has to know which days do not count. The rules here are the federal holiday
set, with the usual weekend observance shift.
"""

from __future__ import annotations

import datetime as dt
from typing import Iterable, List, Set

Date = dt.date


def _nth_weekday(year: int, month: int, weekday: int, n: int) -> Date:
    """The nth given weekday of a month, e.g. 3rd Monday of January."""
    day = dt.date(year, month, 1)
    offset = (weekday - day.weekday()) % 7
    return day + dt.timedelta(days=offset + 7 * (n - 1))


def _last_weekday(year: int, month: int, weekday: int) -> Date:
    """The last given weekday of a month, e.g. last Monday of May."""
    if month == 12:
        day = dt.date(year, 12, 31)
    else:
        day = dt.date(year, month + 1, 1) - dt.timedelta(days=1)
    return day - dt.timedelta(days=(day.weekday() - weekday) % 7)


def _observed(day: Date) -> Date:
    """A Saturday holiday is observed Friday, a Sunday holiday on Monday."""
    if day.weekday() == 5:
        return day - dt.timedelta(days=1)
    if day.weekday() == 6:
        return day + dt.timedelta(days=1)
    return day


def us_federal_holidays(year: int) -> List[Date]:
    """Every US federal holiday in a year, as observed dates, sorted."""
    fixed = [
        dt.date(year, 1, 1),    # New Year's Day
        dt.date(year, 6, 19),   # Juneteenth
        dt.date(year, 7, 4),    # Independence Day
        dt.date(year, 11, 11),  # Veterans Day
        dt.date(year, 12, 25),  # Christmas Day
    ]
    floating = [
        _nth_weekday(year, 1, 0, 3),    # Martin Luther King Jr. Day
        _nth_weekday(year, 2, 0, 3),    # Washington's Birthday
        _last_weekday(year, 5, 0),      # Memorial Day
        _nth_weekday(year, 9, 0, 1),    # Labor Day
        _nth_weekday(year, 10, 0, 2),   # Columbus Day
        _nth_weekday(year, 11, 3, 4),   # Thanksgiving
    ]
    days: Set[Date] = {_observed(day) for day in fixed}
    days.update(floating)
    # A holiday observed on Dec 31 of the previous year can belong to this year.
    days.add(_observed(dt.date(year, 1, 1)))
    return sorted(day for day in days if day.year == year)


def holiday_set(years: Iterable[int]) -> Set[Date]:
    """Federal holidays for every year in the iterable."""
    out: Set[Date] = set()
    for year in years:
        out.update(us_federal_holidays(year))
    return out


def is_business_day(day: Date, holidays: Set[Date]) -> bool:
    return day.weekday() < 5 and day not in holidays


def add_calendar_days(anchor: Date, days: int) -> Date:
    """Deadline `days` calendar days after the anchor (anchor + days)."""
    return anchor + dt.timedelta(days=days)


def add_business_days(anchor: Date, days: int, holidays: Set[Date]) -> Date:
    """Deadline `days` business days after the anchor.

    The anchor itself is not counted, so 5 business days from a Friday is the
    following Friday. Weekends and holidays are skipped.
    """
    if days < 0:
        raise ValueError("business-day windows cannot be negative")
    day = anchor
    remaining = days
    guard = 0
    while remaining > 0:
        day += dt.timedelta(days=1)
        guard += 1
        if guard > days * 4 + 400:
            raise RuntimeError("business-day walk did not terminate")
        if is_business_day(day, holidays):
            remaining -= 1
    return day


def business_days_between(start: Date, end: Date, holidays: Set[Date]) -> int:
    """Business days from start to end, counting the end date and not the start.

    So Friday to the following Monday is 1, and Monday to the next Monday is 5.
    Negative when end is before start. Weekends and holidays never count.
    """
    if end == start:
        return 0
    step = 1 if end > start else -1
    day = start
    count = 0
    while day != end:
        day += dt.timedelta(days=step)
        if is_business_day(day, holidays):
            count += step
    return count
