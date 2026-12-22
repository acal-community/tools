"""Date and time values and their arithmetic (XML Schema 1.1 Part 2, 3.3.7 to 3.3.9 and
Appendix E.3, which Annex C.2.6 and C.3.7 cite).

A ``Temporal`` keeps the seven properties of the XML Schema value: year, month, day, hour,
minute, second and the time zone offset. Years use astronomical numbering, as XML Schema 1.1
does (year 0 is 1 BCE), and the calendar is the proleptic Gregorian one.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from fractions import Fraction


def leap(year: int) -> bool:
    return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)


def days_in_month(year: int, month: int) -> int:
    """daysInMonth of XS 1.1 E.3.1."""
    if month == 2:
        return 29 if leap(year) else 28
    return 30 if month in (4, 6, 9, 11) else 31


def days_from_civil(year: int, month: int, day: int) -> int:
    """Days from 1970-01-01 in the proleptic Gregorian calendar. Exact for every integer year."""
    year -= month <= 2
    era = year // 400
    yoe = year - era * 400
    doy = (153 * (month + (-3 if month > 2 else 9)) + 2) // 5 + day - 1
    doe = yoe * 365 + yoe // 4 - yoe // 100 + doy
    return era * 146097 + doe - 719468


def civil_from_days(days: int) -> tuple[int, int, int]:
    """The inverse of ``days_from_civil``."""
    days += 719468
    era = days // 146097
    doe = days - era * 146097
    yoe = (doe - doe // 1460 + doe // 36524 - doe // 146096) // 365
    doy = doe - (365 * yoe + yoe // 4 - yoe // 100)
    mp = (5 * doy + 2) // 153
    day = doy - (153 * mp + 2) // 5 + 1
    month = mp + 3 if mp < 10 else mp - 9
    return yoe + era * 400 + (month <= 2), month, day


@dataclass(frozen=True)
class Temporal:
    kind: str  # "dateTime", "date" or "time"
    year: int
    month: int
    day: int
    hour: int
    minute: int
    second: Fraction
    tz: int | None  # minutes east of UTC, None when the value has no time zone

    def instant(self, implicit_tz: int) -> Fraction:
        """The value's position on the time line, in seconds (the starting instant of a date;
        a time on the reference date 1972-12-31, as XPath and XQuery Functions compare times)."""
        tz = implicit_tz if self.tz is None else self.tz
        if self.kind == "time":
            days = days_from_civil(1972, 12, 31)
        else:
            days = days_from_civil(self.year, self.month, self.day)
        return (Fraction(days * 86400 + self.hour * 3600 + self.minute * 60)
                + self.second - tz * 60)


def _local_seconds(t: Temporal) -> Fraction:
    return (Fraction(days_from_civil(t.year, t.month, t.day) * 86400
                     + t.hour * 3600 + t.minute * 60) + t.second)


def _from_local_seconds(t: Temporal, total: Fraction) -> Temporal:
    """normalizeSecond of XS 1.1 E.3.2: carry seconds into minutes, hours, days, months, years."""
    whole = total.numerator // total.denominator  # floor
    days, rest = divmod(whole, 86400)
    year, month, day = civil_from_days(days)
    hour, rest = divmod(rest, 3600)
    minute, sec = divmod(rest, 60)
    return replace(t, year=year, month=month, day=day, hour=hour, minute=minute,
                   second=Fraction(sec) + (total - whole))


def normalize(t: Temporal) -> Temporal:
    """A dateTime written 24:00:00 is the first instant of the next day (XS 1.1 3.3.7.2);
    newDateTime normalizes it so. A time's 24:00:00 is already 00:00:00 when read."""
    if t.kind == "dateTime" and t.hour == 24:
        return _from_local_seconds(t, _local_seconds(t))
    return t


def plus_duration(t: Temporal, months: int, seconds: Fraction) -> Temporal:
    """dateTimePlusDuration of XS 1.1 E.3.3: add the months and normalize the month; pin the day
    to the last day of the resulting month; add the seconds and carry; keep the time zone.

    For a date, the same algorithm with no hour, minute or second (they stay absent, here 0)."""
    t = normalize(t)
    month = t.month + months
    year = t.year + (month - 1) // 12  # normalizeMonth: div and mod are floor operations
    month = (month - 1) % 12 + 1
    day = min(t.day, days_in_month(year, month))  # "pin the value if necessary"
    pinned = replace(t, year=year, month=month, day=day)
    if seconds == 0:
        return pinned
    return _from_local_seconds(pinned, _local_seconds(pinned) + seconds)
