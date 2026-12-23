import datetime as dt
import json
import unittest

from appealclock.clock import build_report
from appealclock.render import build_html, money, render_csv, render_json, render_text
from appealclock.rules import parse_rules

RULES = parse_rules(
    {
        "default": {"days": 120, "basis": "calendar"},
        "payers": {
            "Aetna": {"levels": [{"level": 1, "days": 180, "basis": "calendar"}]},
            "Cigna": {"levels": [{"level": 1, "days": 60, "basis": "business"}]},
        },
    },
    years=[2026, 2027],
)

AS_OF = dt.date(2026, 12, 23)

ROWS = [
    {"claim_id": "CLM-1", "payer": "Aetna", "denial_date": "2026-06-01", "amount": "1000.00",
     "reason": "CO-197", "owner": "Priya"},
    {"claim_id": "CLM-2", "payer": "Cigna", "denial_date": "2026-12-01", "amount": "250.50",
     "reason": "CO-16", "owner": "Arun"},
]


class RenderTests(unittest.TestCase):
    def setUp(self):
        self.report = build_report(ROWS, rules=RULES, as_of=AS_OF, soon_days=14)

    def test_money_formatting(self):
        self.assertEqual(money(1234.5), "$1,234.50")

    def test_text_has_header_and_rows(self):
        text = render_text(self.report)
        self.assertIn("appealclock 1.0.0  as of 2026-12-23", text)
        self.assertIn("CLM-1", text)
        self.assertIn("expired", text)
        self.assertIn("at risk", text)

    def test_text_reports_counts(self):
        text = render_text(self.report)
        self.assertIn("2 denials", text)
        self.assertIn("1 expired", text)

    def test_json_round_trips(self):
        payload = json.loads(render_json(self.report))
        self.assertEqual(payload["tool"], "appealclock")
        self.assertEqual(payload["as_of"], "2026-12-23")
        self.assertEqual(payload["counts"]["expired"], 1)
        self.assertEqual(payload["deadlines"][0]["claim_id"], "CLM-1")
        self.assertEqual(payload["deadlines"][0]["status"], "expired")
        self.assertEqual(payload["lost"], 1000.0)

    def test_json_carries_business_days_left_for_business_rules(self):
        payload = json.loads(render_json(self.report))
        cigna = [item for item in payload["deadlines"] if item["claim_id"] == "CLM-2"][0]
        self.assertEqual(cigna["basis"], "business")
        self.assertIsInstance(cigna["business_days_left"], int)

    def test_csv_header_and_row_count(self):
        lines = render_csv(self.report).strip().splitlines()
        self.assertEqual(lines[0].split(",")[0], "claim_id")
        self.assertEqual(len(lines), 3)
        self.assertIn("Appeal L1 due", lines[1])

    def test_html_is_self_contained_and_light_first(self):
        page = build_html(self.report, source="denials.csv", generated_at=dt.datetime(2026, 12, 23, 21, 0))
        self.assertTrue(page.startswith("<!DOCTYPE html>"))
        self.assertIn("Codifyre AI", page)
        self.assertIn("theme-toggle", page)
        self.assertIn("codifyre-appealclock-theme", page)
        self.assertIn("localStorage", page)
        self.assertNotIn("<body class=\"dark\"", page)
        self.assertIn("denials.csv", page)

    def test_html_escapes_data(self):
        rows = [{"claim_id": "<script>alert(1)</script>", "payer": "Aetna & Co",
                 "denial_date": "2026-12-01", "amount": "10"}]
        page = build_html(build_report(rows, rules=RULES, as_of=AS_OF))
        self.assertNotIn("<script>alert(1)</script>", page)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", page)
        self.assertIn("Aetna &amp; Co", page)

    def test_html_shows_status_pills(self):
        page = build_html(self.report)
        self.assertIn('class="pill expired"', page)

    def test_html_reports_unreadable_rows(self):
        report = build_report([{"claim_id": "BAD", "payer": "Aetna", "denial_date": "x"}],
                              rules=RULES, as_of=AS_OF)
        page = build_html(report)
        self.assertIn("Rows that could not be read", page)
        self.assertIn("BAD", page)

    def test_html_has_payer_and_owner_panels(self):
        page = build_html(self.report)
        self.assertIn("By payer", page)
        self.assertIn("By owner", page)
        self.assertIn("Priya", page)

    def test_html_only_uses_google_fonts_as_external_asset(self):
        page = build_html(self.report)
        self.assertNotIn("<img", page)
        self.assertEqual(page.count("https://"), 3)  # three font links only


if __name__ == "__main__":
    unittest.main()
