"""Rule-based Japanese national holiday and statutory day-off lookup (1955-2099).

Implements the Act on National Holidays (国民の祝日に関する法律, 昭和23年法律第178号),
its historical amendments, one-off imperial ceremony holiday acts, and the 2020/2021
Tokyo Olympic/Paralympic special holiday relocation acts, using Cabinet Office
publication names (with substitute and citizen's holidays labeled "休日").
"""

from __future__ import annotations

import datetime
import functools
import math
import sys

MIN_YEAR = 1955
MAX_YEAR = 2099

_ONE_DAY = datetime.timedelta(days=1)
_TWO_DAYS = datetime.timedelta(days=2)

# Effective dates of statutory amendments affecting Article 3 holidays.
_SUBSTITUTE_HOLIDAY_START = datetime.date(1973, 4, 12)  # 昭和48年法律第10号
_CITIZENS_HOLIDAY_START = datetime.date(1985, 12, 27)   # 昭和60年法律第103号

# One-off imperial ceremony holidays enacted by individual statutes.
# Labels follow the Cabinet Office official holiday list (syukujitsu.csv).
_IMPERIAL_HOLIDAYS: dict[int, tuple[tuple[int, int, str], ...]] = {
    1959: ((4, 10, "結婚の儀"),),        # 昭和34年法律第16号 (皇太子明仁親王の結婚の儀)
    1989: ((2, 24, "大喪の礼"),),        # 平成元年法律第4号 (昭和天皇の大喪の礼)
    1990: ((11, 12, "即位礼正殿の儀"),),  # 平成2年法律第24号 (即位礼正殿の儀)
    1993: ((6, 9, "結婚の儀"),),         # 平成5年法律第32号 (皇太子徳仁親王の結婚の儀)
    2019: (
        (5, 1, "休日（祝日扱い）"),       # 平成30年法律第99号 (天皇の即位の日)
        (10, 22, "休日（祝日扱い）"),     # 平成30年法律第99号 (即位礼正殿の儀の行われる日)
    ),
}


def _nth_monday(year: int, month: int, n: int) -> int:
    """Return the day-of-month of the n-th Monday (1-indexed) in year/month."""
    first_weekday = datetime.date(year, month, 1).weekday()  # Mon=0 .. Sun=6
    first_monday = 1 + (7 - first_weekday) % 7
    return first_monday + 7 * (n - 1)


def _vernal_equinox_day(year: int) -> int:
    """Return the March day of Vernal Equinox Day (春分の日) for 1955-2099.

    Uses the standard approximation published in Shin-Koyomi Benricho
    (derived from Maritime Safety Agency / NAOJ calculations).
    """
    if year <= 1979:
        return math.floor(
            20.8357 + 0.242194 * (year - 1980) - math.trunc((year - 1983) / 4)
        )
    return math.floor(
        20.8431 + 0.242194 * (year - 1980) - math.trunc((year - 1980) / 4)
    )


def _autumnal_equinox_day(year: int) -> int:
    """Return the September day of Autumnal Equinox Day (秋分の日) for 1955-2099.

    Uses the standard approximation published in Shin-Koyomi Benricho
    (derived from Maritime Safety Agency / NAOJ calculations).
    """
    if year <= 1979:
        return math.floor(
            23.2588 + 0.242194 * (year - 1980) - math.trunc((year - 1983) / 4)
        )
    return math.floor(
        23.2488 + 0.242194 * (year - 1980) - math.trunc((year - 1980) / 4)
    )


def _national_holidays(year: int) -> dict[datetime.date, str]:
    """Compute statutory national holidays (国民の祝日) and special treated days."""
    days: dict[datetime.date, str] = {}

    def add(month: int, day: int, name: str) -> None:
        days[datetime.date(year, month, day)] = name

    # 元日 (1948-)
    add(1, 1, "元日")

    # 成人の日 (1949-1999: Jan 15; 2000-: 2nd Monday of Jan, 平成10年法律第141号)
    if year < 2000:
        add(1, 15, "成人の日")
    else:
        add(1, _nth_monday(year, 1, 2), "成人の日")

    # 建国記念の日 (1967-: Feb 11, 昭和41年法律第86号 & 昭和41年政令第376号)
    if year >= 1967:
        add(2, 11, "建国記念の日")

    # 天皇誕生日 (1949-1988: Apr 29; 1989-2018: Dec 23; 2019: none; 2020-: Feb 23)
    if year <= 1988:
        add(4, 29, "天皇誕生日")
    elif year <= 2018:
        add(12, 23, "天皇誕生日")
    elif year >= 2020:
        add(2, 23, "天皇誕生日")

    # 春分の日 (1949-)
    add(3, _vernal_equinox_day(year), "春分の日")

    # 4月29日: みどりの日 (1989-2006, 平成元年法律第5号) -> 昭和の日 (2007-, 平成17年法律第43号)
    if 1989 <= year <= 2006:
        add(4, 29, "みどりの日")
    elif year >= 2007:
        add(4, 29, "昭和の日")

    # 憲法記念日 (1949-)
    add(5, 3, "憲法記念日")

    # みどりの日 (2007-: May 4, 平成17年法律第43号)
    if year >= 2007:
        add(5, 4, "みどりの日")

    # こどもの日 (1949-)
    add(5, 5, "こどもの日")

    # 海の日 (1996-2002: Jul 20; 2003-: 3rd Mon of Jul; 2020/2021 Olympic moves)
    if year == 2020:
        add(7, 23, "海の日")  # 平成30年法律第57号
    elif year == 2021:
        add(7, 22, "海の日")  # 令和2年法律第68号
    elif year >= 2003:
        add(7, _nth_monday(year, 7, 3), "海の日")
    elif year >= 1996:
        add(7, 20, "海の日")

    # 山の日 (2016-: Aug 11; 2020/2021 Olympic moves)
    if year == 2020:
        add(8, 10, "山の日")  # 平成30年法律第57号
    elif year == 2021:
        add(8, 8, "山の日")   # 令和2年法律第68号
    elif year >= 2016:
        add(8, 11, "山の日")

    # 敬老の日 (1966-2002: Sep 15; 2003-: 3rd Mon of Sep)
    if year >= 2003:
        add(9, _nth_monday(year, 9, 3), "敬老の日")
    elif year >= 1966:
        add(9, 15, "敬老の日")

    # 秋分の日 (1948-)
    add(9, _autumnal_equinox_day(year), "秋分の日")

    # 体育の日 (1966-1999: Oct 10; 2000-2019: 2nd Mon of Oct)
    # -> スポーツの日 (2020-: 2nd Mon of Oct; 2020/2021 Olympic moves)
    if year == 2020:
        add(7, 24, "スポーツの日")  # 平成30年法律第57号
    elif year == 2021:
        add(7, 23, "スポーツの日")  # 令和2年法律第68号
    elif year >= 2022:
        add(10, _nth_monday(year, 10, 2), "スポーツの日")
    elif year == 2019:
        add(10, _nth_monday(year, 10, 2), "体育の日（スポーツの日）")
    elif year >= 2000:
        add(10, _nth_monday(year, 10, 2), "体育の日")
    elif year >= 1966:
        add(10, 10, "体育の日")

    # 文化の日 (1948-)
    add(11, 3, "文化の日")

    # 勤労感謝の日 (1948-)
    add(11, 23, "勤労感謝の日")

    # One-off statutory imperial ceremony holidays (treated as national holidays
    # for Article 3 sandwich/substitute calculation where applicable).
    for month, day, name in _IMPERIAL_HOLIDAYS.get(year, ()):
        add(month, day, name)

    return days


@functools.lru_cache(maxsize=None)
def year_holidays(year: int) -> dict[tuple[int, int], str]:
    """Return a mapping of (month, day) -> holiday name for a supported year."""
    if not (MIN_YEAR <= year <= MAX_YEAR):
        raise ValueError(f"Year out of range ({MIN_YEAR}-{MAX_YEAR}): {year}")

    national = _national_holidays(year)
    result: dict[datetime.date, str] = dict(national)

    # Article 3 Paragraph 2: Substitute holidays (振替休日)
    for d in sorted(national):
        if d >= _SUBSTITUTE_HOLIDAY_START and d.weekday() == 6:  # Sunday
            candidate = d + _ONE_DAY
            if year >= 2007:
                while candidate in national:
                    candidate += _ONE_DAY
            if candidate not in national and candidate.year == year:
                result[candidate] = "休日"

    # Article 3 Paragraph 3: Citizen's holidays (国民の休日)
    if year >= 1986:
        for d in national:
            mid = d + _ONE_DAY
            after = d + _TWO_DAYS
            if (
                mid >= _CITIZENS_HOLIDAY_START
                and after in national
                and mid not in national
                and mid.year == year
            ):
                # Before 2007-01-01, Sundays were explicitly excluded.
                if year < 2007 and mid.weekday() == 6:
                    continue
                result.setdefault(mid, "休日")

    return {(d.month, d.day): name for d, name in result.items()}


def _parse_iso_date(text: str) -> tuple[int, int, int]:
    """Strictly parse a zero-padded YYYY-MM-DD date within 1955-01-01..2099-12-31."""
    if (
        len(text) != 10
        or text[4] != "-"
        or text[7] != "-"
        or not text.isascii()
        or not (text[0:4].isdigit() and text[5:7].isdigit() and text[8:10].isdigit())
    ):
        raise ValueError(f"Invalid date format (expected YYYY-MM-DD): {text!r}")
    year = int(text[0:4])
    month = int(text[5:7])
    day = int(text[8:10])
    if not (MIN_YEAR <= year <= MAX_YEAR):
        raise ValueError(f"Date out of range ({MIN_YEAR}-{MAX_YEAR}): {text!r}")
    # Validate calendar date (including leap years).
    datetime.date(year, month, day)
    return year, month, day


def holiday_name(date_str: str) -> str:
    """Return the holiday/day-off name for YYYY-MM-DD, or '-' if not a holiday."""
    year, month, day = _parse_iso_date(date_str)
    return year_holidays(year).get((month, day), "-")


def _configure_stdio() -> None:
    if hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    _configure_stdio()
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        sys.stderr.write("Usage: python jpholidays.py (--batch | YYYY-MM-DD)\n")
        return 2

    if args[0] == "--batch":
        try:
            outputs = [holiday_name(line.rstrip("\r\n")) for line in sys.stdin]
        except ValueError as exc:
            sys.stderr.write(f"Error: {exc}\n")
            return 1
        if outputs:
            sys.stdout.write("\n".join(outputs) + "\n")
        return 0

    try:
        sys.stdout.write(holiday_name(args[0]) + "\n")
    except ValueError as exc:
        sys.stderr.write(f"Error: {exc}\n")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
