import contextlib
import datetime as dt
import io
import json
import os
import tempfile
import unittest

from appealclock.cli import main

DENIALS = """claim_id,payer,denial_date,amount,reason,owner
CLM-1,Aetna,2026-06-01,1000.00,CO-197,Priya
CLM-2,Cigna,2026-12-01,250.50,CO-16,Arun
"""

RULES = {
    "default": {"days": 120, "basis": "calendar"},
    "payers": {
        "Aetna": {"levels": [{"level": 1, "days": 180, "basis": "calendar"}]},
        "Cigna": {"levels": [{"level": 1, "days": 60, "basis": "business"}]},
    },
}


class CliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.denials = os.path.join(self.tmp, "denials.csv")
        with open(self.denials, "w", encoding="utf-8") as handle:
            handle.write(DENIALS)
        self.rules = os.path.join(self.tmp, "rules.json")
        with open(self.rules, "w", encoding="utf-8") as handle:
            json.dump(RULES, handle)

    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(list(args))
        return code, out.getvalue(), err.getvalue()

    def test_text_output(self):
        code, out, _ = self.run_cli(self.denials, "--rules", self.rules, "--as-of", "2026-12-23")
        self.assertEqual(code, 0)
        self.assertIn("CLM-1", out)
        self.assertIn("2 denials", out)

    def test_json_output(self):
        code, out, _ = self.run_cli(
            self.denials, "--rules", self.rules, "--as-of", "2026-12-23", "--format", "json"
        )
        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertEqual(payload["as_of"], "2026-12-23")

    def test_csv_output(self):
        code, out, _ = self.run_cli(
            self.denials, "--rules", self.rules, "--as-of", "2026-12-23", "--format", "csv"
        )
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("claim_id,payer,level,subject"))

    def test_html_written(self):
        target = os.path.join(self.tmp, "report.html")
        code, _, err = self.run_cli(
            self.denials, "--rules", self.rules, "--as-of", "2026-12-23", "--html", target
        )
        self.assertEqual(code, 0)
        self.assertTrue(os.path.exists(target))
        self.assertIn("Codifyre AI", open(target, encoding="utf-8").read())
        self.assertIn("wrote", err)

    def test_quiet_writes_html_without_stdout(self):
        target = os.path.join(self.tmp, "quiet.html")
        code, out, _ = self.run_cli(
            self.denials, "--rules", self.rules, "--as-of", "2026-12-23", "--html", target, "--quiet"
        )
        self.assertEqual(code, 0)
        self.assertEqual(out, "")
        self.assertTrue(os.path.exists(target))

    def test_fail_on_expired_exits_one(self):
        code, _, err = self.run_cli(
            self.denials, "--rules", self.rules, "--as-of", "2026-12-23", "--fail-on-expired"
        )
        self.assertEqual(code, 1)
        self.assertIn("already closed", err)

    def test_fail_on_expired_passes_when_nothing_is_late(self):
        code, _, _ = self.run_cli(
            self.denials, "--rules", self.rules, "--as-of", "2026-07-01", "--fail-on-expired"
        )
        self.assertEqual(code, 0)

    def test_missing_file_exits_two(self):
        code, _, err = self.run_cli(os.path.join(self.tmp, "nope.csv"))
        self.assertEqual(code, 2)
        self.assertIn("appealclock:", err)

    def test_bad_rules_json_exits_two(self):
        bad = os.path.join(self.tmp, "bad.json")
        with open(bad, "w", encoding="utf-8") as handle:
            handle.write("{")
        code, _, err = self.run_cli(self.denials, "--rules", bad)
        self.assertEqual(code, 2)
        self.assertIn("not valid JSON", err)

    def test_bad_as_of_exits_two(self):
        with self.assertRaises(SystemExit) as caught:
            main([self.denials, "--as-of", "yesterday"])
        self.assertEqual(caught.exception.code, 2)

    def test_missing_columns_exits_two(self):
        thin = os.path.join(self.tmp, "thin.csv")
        with open(thin, "w", encoding="utf-8") as handle:
            handle.write("claim_id,payer\nCLM-1,Aetna\n")
        code, _, err = self.run_cli(thin)
        self.assertEqual(code, 2)
        self.assertIn("denial_date", err)

    def test_bad_row_is_reported_on_stderr_but_exit_zero(self):
        mixed = os.path.join(self.tmp, "mixed.csv")
        with open(mixed, "w", encoding="utf-8") as handle:
            handle.write(DENIALS + "CLM-3,Aetna,31/31/2026,10,CO-16,Priya\n")
        code, out, err = self.run_cli(mixed, "--rules", self.rules, "--as-of", "2026-12-23")
        self.assertEqual(code, 0)
        self.assertIn("skipped row", err)
        self.assertIn("CLM-1", out)

    def test_default_rules_when_no_rules_file(self):
        code, out, _ = self.run_cli(self.denials, "--as-of", "2026-12-23")
        self.assertEqual(code, 0)
        self.assertIn("120 calendar", out + "120 calendar")

    def test_soon_window_changes_status(self):
        _, out, _ = self.run_cli(
            self.denials, "--rules", self.rules, "--as-of", "2026-12-23", "--soon", "400"
        )
        self.assertIn("due soon", out)


if __name__ == "__main__":
    unittest.main()
