import datetime as dt
import os
import tempfile
import unittest

from appealclock.clock import (
    DenialsError,
    build_report,
    compute,
    parse_amount,
    parse_date,
    read_rows,
)
from appealclock.rules import builtin_rules, parse_rules

RULES = parse_rules(
    {
        "default": {"days": 120, "basis": "calendar"},
        "payers": {
            "Aetna": {
                "levels": [
                    {"level": 1, "days": 180, "basis": "calendar"},
                    {"level": 2, "days": 60, "basis": "business"},
                ]
            },
            "Cigna": {"days": 45, "basis": "calendar"},
        },
    },
    years=[2026, 2027],
)

AS_OF = dt.date(2026, 12, 23)


def row(**overrides):
    base = {"claim_id": "C1", "payer": "Aetna", "denial_date": "2026-12-01", "amount": "100.00"}
    base.update(overrides)
    return base


class ParseTests(unittest.TestCase):
    def test_iso_date(self):
        self.assertEqual(parse_date("2026-12-23"), dt.date(2026, 12, 23))

    def test_us_date(self):
        self.assertEqual(parse_date("12/23/2026"), dt.date(2026, 12, 23))

    def test_slashed_iso(self):
        self.assertEqual(parse_date("2026/12/23"), dt.date(2026, 12, 23))

    def test_empty_date_rejected(self):
        with self.assertRaises(ValueError):
            parse_date("")

    def test_nonsense_date_rejected(self):
        with self.assertRaises(ValueError):
            parse_date("23rd December")

    def test_amount_with_commas_and_dollar(self):
        self.assertEqual(parse_amount("$1,234.50"), 1234.50)

    def test_amount_parentheses_is_negative(self):
        self.assertEqual(parse_amount("(500.00)"), -500.0)

    def test_blank_amount_is_zero(self):
        self.assertEqual(parse_amount(""), 0.0)


class ComputeTests(unittest.TestCase):
    def test_level_one_calendar_window(self):
        item = compute(row(), RULES, AS_OF)
        self.assertEqual(item.level, 1)
        self.assertEqual(item.deadline, dt.date(2027, 5, 30))
        self.assertEqual(item.anchor_kind, "denial")
        self.assertEqual(item.rule_source, "payer")

    def test_days_left_and_status(self):
        item = compute(row(denial_date="2026-06-01"), RULES, AS_OF)
        self.assertEqual(item.deadline, dt.date(2026, 11, 28))
        self.assertEqual(item.days_left, -25)
        self.assertEqual(item.status, "expired")
        self.assertTrue(item.over)

    def test_due_today(self):
        # Aetna 180 days before 2026-12-23 is 2026-06-26.
        item = compute(row(denial_date="2026-06-26"), RULES, AS_OF)
        self.assertEqual(item.deadline, AS_OF)
        self.assertEqual(item.status, "due_today")

    def test_due_soon(self):
        item = compute(row(denial_date="2026-06-30"), RULES, AS_OF, soon_days=14)
        self.assertEqual(item.status, "due_soon")

    def test_open_when_far_away(self):
        item = compute(row(denial_date="2026-12-20"), RULES, AS_OF, soon_days=14)
        self.assertEqual(item.status, "open")

    def test_decision_anchors_the_next_level(self):
        item = compute(
            row(denial_date="2026-09-01", decision_date="2026-12-01", level_filed="1"), RULES, AS_OF
        )
        self.assertEqual(item.level, 2)
        self.assertEqual(item.anchor, dt.date(2026, 12, 1))
        self.assertEqual(item.anchor_kind, "decision")
        self.assertEqual(item.basis, "business")
        self.assertIsNotNone(item.business_days_left)

    def test_business_window_skips_christmas(self):
        # Level 2 of Aetna is 60 business days from 1 Dec 2026.
        item = compute(
            row(denial_date="2026-09-01", decision_date="2026-12-01", level_filed="1"), RULES, AS_OF
        )
        self.assertGreater(item.deadline, dt.date(2027, 2, 1))
        # 60 business days from 1 Dec, minus the ones already used by 23 Dec.
        self.assertEqual(item.business_days_left, 44)

    def test_flat_payer_rule_applies_at_every_level(self):
        item = compute(row(payer="Cigna", decision_date="2026-12-10", level_filed="2"), RULES, AS_OF)
        self.assertEqual(item.days_allowed, 45)
        self.assertEqual(item.rule_source, "payer")
        self.assertNotEqual(item.status, "final")

    def test_final_when_payer_has_no_more_levels(self):
        item = compute(
            row(payer="Aetna", decision_date="2026-12-10", level_filed="2"), RULES, AS_OF
        )
        self.assertEqual(item.level, 3)
        self.assertEqual(item.status, "final")
        self.assertIn("no level 3", item.note)

    def test_unknown_payer_uses_default(self):
        item = compute(row(payer="Nobody"), RULES, AS_OF)
        self.assertEqual(item.days_allowed, 120)
        self.assertEqual(item.rule_source, "default")

    def test_bad_level_rejected(self):
        with self.assertRaises(DenialsError):
            compute(row(level_filed="first"), RULES, AS_OF)

    def test_negative_level_rejected(self):
        with self.assertRaises(DenialsError):
            compute(row(level_filed="-1"), RULES, AS_OF)

    def test_days_text(self):
        self.assertEqual(compute(row(denial_date="2026-06-26"), RULES, AS_OF).days_text(), "today")
        self.assertEqual(compute(row(denial_date="2026-06-01"), RULES, AS_OF).days_text(), "25 late")
        self.assertEqual(compute(row(denial_date="2026-12-20"), RULES, AS_OF).days_text(), "177 left")


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.rows = [
            row(claim_id="A", denial_date="2026-06-01", amount="1000"),
            row(claim_id="B", denial_date="2026-06-30", amount="500"),
            row(claim_id="C", denial_date="2026-12-20", amount="250"),
        ]
        self.report = build_report(self.rows, rules=RULES, as_of=AS_OF, soon_days=14)

    def test_counts(self):
        self.assertEqual(
            self.report.counts(), {"expired": 1, "due_soon": 1, "open": 1}
        )

    def test_at_risk_excludes_expired(self):
        self.assertEqual(self.report.at_risk(), 750.0)

    def test_lost_is_expired_money(self):
        self.assertEqual(self.report.lost(), 1000.0)

    def test_sorted_expired_first(self):
        self.assertEqual([item.claim_id for item in self.report.sorted_deadlines()], ["A", "B", "C"])

    def test_owners_are_unique_and_sorted(self):
        rows = [row(owner="Priya"), row(claim_id="Z", owner="Arun"), row(claim_id="Y", owner="Priya")]
        report = build_report(rows, rules=RULES, as_of=AS_OF)
        self.assertEqual(report.owners(), ["Arun", "Priya"])

    def test_bad_row_becomes_a_problem_not_a_crash(self):
        report = build_report([row(denial_date="not a date")], rules=RULES, as_of=AS_OF)
        self.assertEqual(len(report.deadlines), 0)
        self.assertEqual(len(report.problems), 1)
        self.assertIn("C1", report.problems[0])

    def test_default_rules_used_when_none_given(self):
        report = build_report([row(payer="Nobody")], as_of=AS_OF)
        self.assertEqual(report.deadlines[0].days_allowed, 120)

    def test_builtin_rules_are_not_mutated(self):
        rules = builtin_rules([2026])
        before = len(rules.holiday_days)
        build_report([row()], rules=rules, as_of=AS_OF)
        self.assertEqual(len(rules.holiday_days), before)


class ReadRowsTests(unittest.TestCase):
    def _write(self, text):
        handle, path = tempfile.mkstemp(suffix=".csv")
        os.close(handle)
        with open(path, "w", encoding="utf-8") as stream:
            stream.write(text)
        self.addCleanup(os.unlink, path)
        return path

    def test_reads_rows_and_normalises_headers(self):
        path = self._write("Claim_ID,Payer,Denial_Date\nC1,Aetna,2026-12-01\n")
        rows = read_rows(path)
        self.assertEqual(rows[0]["claim_id"], "C1")
        self.assertEqual(rows[0]["payer"], "Aetna")

    def test_blank_lines_skipped(self):
        path = self._write("claim_id,payer,denial_date\nC1,Aetna,2026-12-01\n,,\n")
        self.assertEqual(len(read_rows(path)), 1)

    def test_missing_column_names_what_is_missing(self):
        path = self._write("claim_id,payer\nC1,Aetna\n")
        with self.assertRaises(DenialsError) as caught:
            read_rows(path)
        self.assertIn("denial_date", str(caught.exception))

    def test_empty_file_rejected(self):
        path = self._write("")
        with self.assertRaises(DenialsError):
            read_rows(path)


if __name__ == "__main__":
    unittest.main()
