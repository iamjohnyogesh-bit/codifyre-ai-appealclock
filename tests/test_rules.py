import datetime as dt
import json
import os
import tempfile
import unittest

from appealclock.rules import (
    LevelRule,
    RulesError,
    builtin_rules,
    load_rules,
    normalise_payer,
    parse_rules,
)

SAMPLE = {
    "default": {"days": 120, "basis": "calendar"},
    "payers": {
        "Aetna": {
            "levels": [
                {"level": 1, "days": 180, "basis": "calendar"},
                {"level": 2, "days": 60, "basis": "business"},
            ]
        },
        "Cigna": {"days": 45, "basis": "business"},
    },
}


class LevelRuleTests(unittest.TestCase):
    def test_describe(self):
        self.assertEqual(LevelRule(2, 60, "business").describe(), "L2: 60 business days")

    def test_bad_basis_rejected(self):
        with self.assertRaises(RulesError):
            LevelRule(1, 30, "working")

    def test_negative_days_rejected(self):
        with self.assertRaises(RulesError):
            LevelRule(1, -1)

    def test_level_zero_rejected(self):
        with self.assertRaises(RulesError):
            LevelRule(0, 30)


class ParseRulesTests(unittest.TestCase):
    def setUp(self):
        self.rules = parse_rules(SAMPLE, years=[2026])

    def test_payer_lookup_ignores_case_and_spaces(self):
        self.assertIsNotNone(self.rules.payer("  aetna "))
        self.assertEqual(normalise_payer("  Aetna  Health "), "aetna health")

    def test_payer_rule_wins(self):
        rule, source = self.rules.rule_for("Aetna", 1)
        self.assertEqual((rule.days, rule.basis, source), (180, "calendar", "payer"))

    def test_unknown_payer_falls_back_to_default(self):
        rule, source = self.rules.rule_for("Nobody", 1)
        self.assertEqual((rule.days, source), (120, "default"))

    def test_level_missing_falls_back_to_default(self):
        rule, source = self.rules.rule_for("Aetna", 5)
        self.assertEqual((rule.days, source), (120, "default"))

    def test_flat_payer_rule_applies_to_every_level(self):
        rule, source = self.rules.rule_for("Cigna", 3)
        self.assertEqual((rule.days, rule.basis, source), (45, "business", "payer"))

    def test_has_level(self):
        self.assertTrue(self.rules.has_level("Aetna", 2))
        self.assertFalse(self.rules.has_level("Aetna", 3))
        self.assertFalse(self.rules.has_level("Nobody", 1))

    def test_default_holidays_are_federal(self):
        self.assertIn(dt.date(2026, 12, 25), self.rules.holiday_days)

    def test_explicit_holiday_list(self):
        rules = parse_rules({"holidays": ["2026-01-02", "2026-12-24"]})
        self.assertEqual(
            rules.holiday_days, {dt.date(2026, 1, 2), dt.date(2026, 12, 24)}
        )

    def test_bad_holiday_rejected(self):
        with self.assertRaises(RulesError):
            parse_rules({"holidays": ["25-12-2026"]})

    def test_bad_holiday_setting_rejected(self):
        with self.assertRaises(RulesError):
            parse_rules({"holidays": "uk_bank"})

    def test_missing_days_rejected(self):
        with self.assertRaises(RulesError):
            parse_rules({"payers": {"Aetna": {"levels": [{"level": 1}]}}})

    def test_non_object_rejected(self):
        with self.assertRaises(RulesError):
            parse_rules([])  # type: ignore[arg-type]

    def test_empty_levels_rejected(self):
        with self.assertRaises(RulesError):
            parse_rules({"payers": {"Aetna": {"levels": []}}})

    def test_missing_default_gets_120_calendar(self):
        rules = parse_rules({})
        self.assertEqual((rules.default.days, rules.default.basis), (120, "calendar"))


class LoadRulesTests(unittest.TestCase):
    def test_load_from_file(self):
        handle, path = tempfile.mkstemp(suffix=".json")
        os.close(handle)
        try:
            with open(path, "w", encoding="utf-8") as stream:
                json.dump(SAMPLE, stream)
            rules = load_rules(path, years=[2026])
            self.assertEqual(rules.rule_for("Cigna", 1)[0].days, 45)
        finally:
            os.unlink(path)

    def test_invalid_json_names_the_file(self):
        handle, path = tempfile.mkstemp(suffix=".json")
        os.close(handle)
        try:
            with open(path, "w", encoding="utf-8") as stream:
                stream.write("{not json")
            with self.assertRaises(RulesError) as caught:
                load_rules(path)
            self.assertIn(path, str(caught.exception))
        finally:
            os.unlink(path)


class BuiltinRulesTests(unittest.TestCase):
    def test_builtin_is_120_calendar_for_everything(self):
        rules = builtin_rules([2026])
        rule, source = rules.rule_for("Aetna", 2)
        self.assertEqual((rule.days, rule.basis, source), (120, "calendar", "default"))

    def test_builtin_has_federal_holidays(self):
        self.assertIn(dt.date(2026, 7, 3), builtin_rules([2026]).holiday_days)


if __name__ == "__main__":
    unittest.main()
