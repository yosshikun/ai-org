"""Unit and CLI tests for jp-holidays (1955-01-01 to 2099-12-31)."""

from __future__ import annotations

import datetime
import json
import os
import pathlib
import subprocess
import sys
import time
import unittest

PROJECT_DIR = pathlib.Path(__file__).resolve().parent.parent
SRC_DIR = PROJECT_DIR / "src"
SCRIPT = SRC_DIR / "jpholidays.py"
ACCEPTANCE_FILE = PROJECT_DIR / "acceptance" / "cases.jsonl"

sys.path.insert(0, str(SRC_DIR))
import jpholidays  # noqa: E402


class TestHolidayRules(unittest.TestCase):
    def assertHoliday(self, date_str: str, expected: str) -> None:
        self.assertEqual(
            jpholidays.holiday_name(date_str),
            expected,
            f"Unexpected result for {date_str}",
        )

    def test_bounds_and_validation(self) -> None:
        self.assertHoliday("1955-01-01", "元日")
        self.assertHoliday("2099-12-31", "-")
        self.assertHoliday("2000-02-29", "-")
        self.assertHoliday("2024-02-29", "-")

        for bad in (
            "1954-12-31",
            "2100-01-01",
            "2023-02-29",
            "2024-1-1",
            "2024/01/01",
            "2024-13-01",
            "2024-00-10",
            "not-a-date",
            "",
        ):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    jpholidays.holiday_name(bad)

    def test_1955_baseline_nine_holidays(self) -> None:
        expected = {
            "1955-01-01": "元日",
            "1955-01-02": "-",
            "1955-01-15": "成人の日",
            "1955-02-11": "-",
            "1955-02-23": "-",
            "1955-03-21": "春分の日",
            "1955-04-29": "天皇誕生日",
            "1955-05-03": "憲法記念日",
            "1955-05-04": "-",
            "1955-05-05": "こどもの日",
            "1955-07-20": "-",
            "1955-08-11": "-",
            "1955-09-15": "-",
            "1955-09-24": "秋分の日",
            "1955-10-10": "-",
            "1955-11-03": "文化の日",
            "1955-11-23": "勤労感謝の日",
            "1955-12-23": "-",
        }
        for d, name in expected.items():
            self.assertHoliday(d, name)

    def test_1966_amendment(self) -> None:
        self.assertHoliday("1964-10-10", "-")
        self.assertHoliday("1965-09-15", "-")
        self.assertHoliday("1965-10-10", "-")
        self.assertHoliday("1966-02-11", "-")
        self.assertHoliday("1966-06-25", "-")
        self.assertHoliday("1966-09-15", "敬老の日")
        self.assertHoliday("1966-10-10", "体育の日")
        self.assertHoliday("1967-02-11", "建国記念の日")

    def test_substitute_holiday_before_and_after_1973_04_12(self) -> None:
        # Before 1973-04-12: Sunday holidays do not yield substitute holidays.
        self.assertHoliday("1956-01-01", "元日")
        self.assertHoliday("1956-01-02", "-")
        self.assertHoliday("1970-05-03", "憲法記念日")
        self.assertHoliday("1970-05-04", "-")
        self.assertHoliday("1973-02-11", "建国記念の日")
        self.assertHoliday("1973-02-12", "-")

        # Effective 1973-04-12: first substitute holiday is 1973-04-30.
        self.assertHoliday("1973-04-12", "-")
        self.assertHoliday("1973-04-29", "天皇誕生日")
        self.assertHoliday("1973-04-30", "休日")
        self.assertHoliday("1973-09-23", "秋分の日")
        self.assertHoliday("1973-09-24", "休日")

        # Saturday holidays never create substitute holidays.
        self.assertHoliday("2022-01-01", "元日")
        self.assertHoliday("2022-01-03", "-")
        self.assertHoliday("2023-02-11", "建国記念の日")
        self.assertHoliday("2023-02-13", "-")
        self.assertHoliday("2023-09-23", "秋分の日")
        self.assertHoliday("2023-09-25", "-")

    def test_substitute_holiday_2007_roll_forward(self) -> None:
        # 2007: May 3 Thu, 4 Fri, 5 Sat -> no substitute on May 6
        self.assertHoliday("2007-05-06", "-")
        # 2008: May 4 Sun -> rolls past May 5 to May 6 Tue
        self.assertHoliday("2008-05-04", "みどりの日")
        self.assertHoliday("2008-05-06", "休日")
        # 2009: May 3 Sun -> rolls past May 4 & 5 to May 6 Wed
        self.assertHoliday("2009-05-03", "憲法記念日")
        self.assertHoliday("2009-05-06", "休日")
        # 2013: May 5 Sun -> May 6 Mon
        self.assertHoliday("2013-05-05", "こどもの日")
        self.assertHoliday("2013-05-06", "休日")
        # 2025: May 4 Sun -> May 6 Tue
        self.assertHoliday("2025-05-06", "休日")
        # 2026 & 2099: May 3 Sun -> May 6 Wed
        self.assertHoliday("2026-05-06", "休日")
        self.assertHoliday("2099-05-06", "休日")

    def test_citizens_holiday_rules(self) -> None:
        # Before 1985-12-27: May 4 is not a citizen's holiday.
        self.assertHoliday("1982-05-04", "-")
        self.assertHoliday("1985-05-04", "-")
        self.assertHoliday("1985-05-06", "休日")  # 1985-05-05 Sun

        # 1986-2006: Sunday excluded from citizen's holiday (no substitute).
        for y in (1986, 1997, 2003):
            self.assertHoliday(f"{y}-05-04", "-")
            self.assertHoliday(f"{y}-05-06", "-")

        # 1987: May 3 Sun -> May 4 Mon is substitute holiday.
        self.assertHoliday("1987-05-04", "休日")
        self.assertHoliday("1987-05-06", "-")

        # 1988: First ever citizen's holiday (May 4 Wed).
        self.assertHoliday("1988-05-04", "休日")

        # 1991: May 4 Sat is citizen's holiday; May 5 Sun gives May 6 Mon substitute.
        self.assertHoliday("1991-05-04", "休日")
        self.assertHoliday("1991-05-06", "休日")

        # Silver Week sandwiched Tuesdays.
        for d in ("2009-09-22", "2015-09-22", "2026-09-22", "2032-09-21", "2043-09-22"):
            self.assertHoliday(d, "休日")

        # Adjacent holidays do not create a citizen's holiday after.
        self.assertHoliday("2020-09-21", "敬老の日")
        self.assertHoliday("2020-09-22", "秋分の日")
        self.assertHoliday("2020-09-23", "-")
        self.assertHoliday("2076-09-21", "敬老の日")
        self.assertHoliday("2076-09-22", "秋分の日")
        self.assertHoliday("2076-09-23", "-")

    def test_emperors_birthday_and_may4_greenery_transitions(self) -> None:
        self.assertHoliday("1988-04-29", "天皇誕生日")
        self.assertHoliday("1988-12-23", "-")
        self.assertHoliday("1989-01-07", "-")
        self.assertHoliday("1989-01-08", "-")
        self.assertHoliday("1989-02-17", "-")
        self.assertHoliday("1989-04-29", "みどりの日")
        self.assertHoliday("1989-12-23", "天皇誕生日")

        self.assertHoliday("2006-04-29", "みどりの日")
        self.assertHoliday("2006-05-04", "休日")
        self.assertHoliday("2007-04-29", "昭和の日")
        self.assertHoliday("2007-04-30", "休日")
        self.assertHoliday("2007-05-04", "みどりの日")

        self.assertHoliday("2018-02-23", "-")
        self.assertHoliday("2018-12-23", "天皇誕生日")
        self.assertHoliday("2018-12-24", "休日")
        # 2019 has no Emperor's Birthday.
        self.assertHoliday("2019-02-23", "-")
        self.assertHoliday("2019-12-23", "-")
        self.assertHoliday("2020-02-23", "天皇誕生日")
        self.assertHoliday("2020-02-24", "休日")
        self.assertHoliday("2020-12-23", "-")

    def test_happy_monday_and_added_holidays(self) -> None:
        # Marine Day
        self.assertHoliday("1995-07-20", "-")
        self.assertHoliday("1996-07-20", "海の日")
        self.assertHoliday("2002-07-20", "海の日")
        self.assertHoliday("2003-07-20", "-")
        self.assertHoliday("2003-07-21", "海の日")

        # Coming of Age Day
        self.assertHoliday("1999-01-15", "成人の日")
        self.assertHoliday("2000-01-10", "成人の日")
        self.assertHoliday("2000-01-15", "-")

        # Respect for the Aged Day
        self.assertHoliday("2002-09-15", "敬老の日")
        self.assertHoliday("2002-09-16", "休日")
        self.assertHoliday("2003-09-15", "敬老の日")
        self.assertHoliday("2004-09-15", "-")
        self.assertHoliday("2004-09-20", "敬老の日")

        # Health and Sports Day -> Sports Day
        self.assertHoliday("1999-10-10", "体育の日")
        self.assertHoliday("1999-10-11", "休日")
        self.assertHoliday("2000-10-09", "体育の日")
        self.assertHoliday("2000-10-10", "-")
        self.assertHoliday("2019-10-14", "体育の日（スポーツの日）")
        self.assertHoliday("2022-10-10", "スポーツの日")

        # Mountain Day
        self.assertHoliday("2015-08-11", "-")
        self.assertHoliday("2016-08-11", "山の日")

    def test_tokyo_2020_olympic_moves(self) -> None:
        # 2020
        self.assertHoliday("2020-07-20", "-")
        self.assertHoliday("2020-07-23", "海の日")
        self.assertHoliday("2020-07-24", "スポーツの日")
        self.assertHoliday("2020-08-10", "山の日")
        self.assertHoliday("2020-08-11", "-")
        self.assertHoliday("2020-10-12", "-")

        # 2021
        self.assertHoliday("2021-07-19", "-")
        self.assertHoliday("2021-07-22", "海の日")
        self.assertHoliday("2021-07-23", "スポーツの日")
        self.assertHoliday("2021-08-08", "山の日")
        self.assertHoliday("2021-08-09", "休日")
        self.assertHoliday("2021-08-11", "-")
        self.assertHoliday("2021-10-11", "-")

        # 2022 restored & state funeral is not a holiday
        self.assertHoliday("2022-07-18", "海の日")
        self.assertHoliday("2022-08-11", "山の日")
        self.assertHoliday("2022-09-27", "-")
        self.assertHoliday("2022-10-10", "スポーツの日")

    def test_imperial_one_off_holidays(self) -> None:
        self.assertHoliday("1959-04-09", "-")
        self.assertHoliday("1959-04-10", "結婚の儀")
        self.assertHoliday("1959-04-11", "-")

        self.assertHoliday("1989-02-23", "-")
        self.assertHoliday("1989-02-24", "大喪の礼")
        self.assertHoliday("1989-02-25", "-")

        self.assertHoliday("1990-11-11", "-")
        self.assertHoliday("1990-11-12", "即位礼正殿の儀")
        self.assertHoliday("1990-11-13", "-")

        self.assertHoliday("1993-06-08", "-")
        self.assertHoliday("1993-06-09", "結婚の儀")
        self.assertHoliday("1993-06-10", "-")

        # 2019 Golden Week 10-day holiday & Enthronement Ceremony
        self.assertHoliday("2019-04-28", "-")
        self.assertHoliday("2019-04-29", "昭和の日")
        self.assertHoliday("2019-04-30", "休日")
        self.assertHoliday("2019-05-01", "休日（祝日扱い）")
        self.assertHoliday("2019-05-02", "休日")
        self.assertHoliday("2019-05-03", "憲法記念日")
        self.assertHoliday("2019-05-04", "みどりの日")
        self.assertHoliday("2019-05-05", "こどもの日")
        self.assertHoliday("2019-05-06", "休日")
        self.assertHoliday("2019-05-07", "-")
        self.assertHoliday("2019-10-21", "-")
        self.assertHoliday("2019-10-22", "休日（祝日扱い）")
        self.assertHoliday("2019-10-23", "-")

    def test_equinox_boundary_years_and_invariant(self) -> None:
        vernal = {
            1955: 21, 1956: 21, 1960: 20, 1972: 20, 1980: 20,
            1989: 21, 1993: 20, 2022: 21, 2026: 20, 2027: 21,
            2055: 21, 2059: 20, 2088: 20, 2092: 19, 2096: 19, 2099: 20,
        }
        autumnal = {
            1955: 24, 1956: 23, 1967: 24, 1979: 24, 1980: 23,
            1983: 23, 2012: 22, 2016: 22, 2024: 22, 2025: 23,
            2026: 23, 2027: 23, 2074: 23, 2080: 22, 2099: 23,
        }
        for y, d in vernal.items():
            self.assertHoliday(f"{y}-03-{d:02d}", "春分の日")
        for y, d in autumnal.items():
            self.assertHoliday(f"{y}-09-{d:02d}", "秋分の日")

        for y in range(1955, 2100):
            table = jpholidays.year_holidays(y)
            v_days = [k for k, v in table.items() if v == "春分の日"]
            a_days = [k for k, v in table.items() if v == "秋分の日"]
            self.assertEqual(len(v_days), 1, f"Vernal count mismatch in {y}")
            self.assertEqual(len(a_days), 1, f"Autumnal count mismatch in {y}")
            self.assertIn(v_days[0], {(3, 19), (3, 20), (3, 21)})
            self.assertIn(a_days[0], {(9, 22), (9, 23), (9, 24)})


class TestCLI(unittest.TestCase):
    def _run(self, args: list[str], stdin_text: str | None = None) -> subprocess.CompletedProcess[str]:
        env = os.environ.copy()
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        return subprocess.run(
            [sys.executable, "-B", str(SCRIPT), *args],
            input=stdin_text,
            text=True,
            encoding="utf-8",
            capture_output=True,
            env=env,
            check=False,
        )

    def test_single_date_mode(self) -> None:
        res = self._run(["2026-09-22"])
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(res.stdout, "休日\n")

        res_plain = self._run(["2026-09-24"])
        self.assertEqual(res_plain.returncode, 0, res_plain.stderr)
        self.assertEqual(res_plain.stdout, "-\n")

    def test_batch_mode_preserves_order_and_handles_crlf_and_empty(self) -> None:
        res_empty = self._run(["--batch"], stdin_text="")
        self.assertEqual(res_empty.returncode, 0, res_empty.stderr)
        self.assertEqual(res_empty.stdout, "")

        payload = "1955-01-01\r\n1955-01-02\r\n2021-08-08\n2021-08-09\n"
        res = self._run(["--batch"], stdin_text=payload)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(res.stdout, "元日\n-\n山の日\n休日\n")

    def test_invalid_cli_arguments_and_dates(self) -> None:
        for args in ([], ["2024-01-01", "extra"], ["1954-12-31"], ["2023-02-29"]):
            res = self._run(args)
            self.assertNotEqual(res.returncode, 0, f"Expected failure for {args}")

    def test_acceptance_cases_via_batch(self) -> None:
        if not ACCEPTANCE_FILE.exists():
            self.skipTest("acceptance/cases.jsonl not present")
        cases = [
            json.loads(line)
            for line in ACCEPTANCE_FILE.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        stdin_text = "\n".join(c["in"] for c in cases) + "\n"
        res = self._run(["--batch"], stdin_text=stdin_text)
        self.assertEqual(res.returncode, 0, res.stderr)
        got = res.stdout.splitlines()
        self.assertEqual(len(got), len(cases))
        mismatches = [
            (c["in"], c["out"], g)
            for c, g in zip(cases, got)
            if g != c["out"]
        ]
        self.assertEqual(mismatches, [], f"Mismatches: {mismatches[:10]}")

    def test_batch_10000_dates_performance(self) -> None:
        start_date = datetime.date(1999, 1, 1)
        dates = [
            (start_date + datetime.timedelta(days=i)).isoformat()
            for i in range(10_000)
        ]
        stdin_text = "\n".join(dates) + "\n"
        t0 = time.perf_counter()
        res = self._run(["--batch"], stdin_text=stdin_text)
        elapsed = time.perf_counter() - t0
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(len(res.stdout.splitlines()), 10_000)
        self.assertLess(elapsed, 5.0, f"10,000-date batch too slow: {elapsed:.3f}s")


if __name__ == "__main__":
    unittest.main()
