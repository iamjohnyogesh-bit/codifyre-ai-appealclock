"""Payer appeal rules: how many days, which kind of day, anchored where.

A rules file is JSON:

    {
      "default": {"days": 120, "basis": "calendar"},
      "holidays": "us_federal",
      "payers": {
        "Aetna": {"levels": [
          {"level": 1, "days": 180, "basis": "calendar"},
          {"level": 2, "days": 60,  "basis": "business"}
        ]}
      }
    }

`basis` is "calendar" or "business". A payer can also carry a flat rule
without levels, which then applies to every level. Payer matching ignores case
and surrounding spaces.
"""

from __future__ import annotations

import datetime as dt
import json
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set

from .holidays import holiday_set, us_federal_holidays

BASES = ("calendar", "business")


class RulesError(ValueError):
    """Raised when a rules file cannot be understood."""


@dataclass(frozen=True)
class LevelRule:
    level: int
    days: int
    basis: str = "calendar"

    def __post_init__(self) -> None:
        if self.level < 1:
            raise RulesError(f"level must be 1 or more, got {self.level}")
        if self.days < 0:
            raise RulesError(f"days must not be negative, got {self.days}")
        if self.basis not in BASES:
            raise RulesError(f"basis must be one of {BASES}, got {self.basis!r}")

    def describe(self) -> str:
        return f"L{self.level}: {self.days} {self.basis} days"


@dataclass
class PayerRule:
    name: str
    levels: List[LevelRule] = field(default_factory=list)
    flat: bool = False

    def for_level(self, level: int) -> Optional[LevelRule]:
        """The rule for one level.

        A flat payer rule (no "levels" list) means the same window at every
        level, so it answers for any level asked.
        """
        if self.flat and self.levels:
            return self.levels[0]
        for rule in self.levels:
            if rule.level == level:
                return rule
        return None

    @property
    def max_level(self) -> int:
        return max((rule.level for rule in self.levels), default=0)


@dataclass
class Rules:
    payers: Dict[str, PayerRule]
    default: LevelRule
    holiday_days: Set[dt.date]

    def payer(self, name: str) -> Optional[PayerRule]:
        return self.payers.get(normalise_payer(name))

    def rule_for(self, payer: str, level: int) -> tuple:
        """The rule to apply and whether it came from a payer or the default."""
        found = self.payer(payer)
        if found is not None:
            rule = found.for_level(level)
            if rule is not None:
                return rule, "payer"
        return LevelRule(level, self.default.days, self.default.basis), "default"

    def has_level(self, payer: str, level: int) -> bool:
        found = self.payer(payer)
        return bool(found and found.for_level(level))

    def is_final(self, payer: str, level: int) -> bool:
        """True when a payer names levels and has none left at this level."""
        found = self.payer(payer)
        if found is None or found.flat:
            return False
        return found.for_level(level) is None


def normalise_payer(name: str) -> str:
    return " ".join((name or "").split()).casefold()


def _level_from(raw: dict, fallback_level: int) -> LevelRule:
    try:
        level = int(raw.get("level", fallback_level))
    except (TypeError, ValueError) as exc:
        raise RulesError(f"level is not a number: {raw.get('level')!r}") from exc
    try:
        days = int(raw["days"])
    except KeyError as exc:
        raise RulesError("a rule is missing 'days'") from exc
    except (TypeError, ValueError) as exc:
        raise RulesError(f"days is not a number: {raw.get('days')!r}") from exc
    basis = str(raw.get("basis", "calendar")).strip().lower() or "calendar"
    return LevelRule(level, days, basis)


def parse_rules(data: dict, years: Optional[List[int]] = None) -> Rules:
    """Turn a loaded rules dictionary into a Rules object."""
    if not isinstance(data, dict):
        raise RulesError("the rules file must contain a JSON object")

    default_raw = data.get("default") or {"days": 120, "basis": "calendar"}
    if not isinstance(default_raw, dict):
        raise RulesError("'default' must be an object")
    default = _level_from({**default_raw, "level": 1}, 1)

    payers: Dict[str, PayerRule] = {}
    raw_payers = data.get("payers") or {}
    if not isinstance(raw_payers, dict):
        raise RulesError("'payers' must be an object keyed by payer name")
    for name, body in raw_payers.items():
        if not isinstance(body, dict):
            raise RulesError(f"payer {name!r} must be an object")
        if "levels" in body:
            levels_raw = body["levels"]
            if not isinstance(levels_raw, list) or not levels_raw:
                raise RulesError(f"payer {name!r}: 'levels' must be a non-empty list")
            levels = [_level_from(item, index + 1) for index, item in enumerate(levels_raw)]
            payers[normalise_payer(name)] = PayerRule(name=name.strip(), levels=levels)
        else:
            levels = [_level_from(body, 1)]
            payers[normalise_payer(name)] = PayerRule(name=name.strip(), levels=levels, flat=True)

    holidays: Set[dt.date] = set()
    setting = data.get("holidays", "us_federal")
    if isinstance(setting, str) and setting.lower() in ("us_federal", "us", "federal"):
        span = years or [dt.date.today().year]
        holidays = holiday_set(span)
    elif isinstance(setting, list):
        for item in setting:
            try:
                holidays.add(dt.date.fromisoformat(str(item).strip()))
            except ValueError as exc:
                raise RulesError(f"holiday is not a YYYY-MM-DD date: {item!r}") from exc
    elif setting not in (None, ""):
        raise RulesError("'holidays' must be 'us_federal' or a list of dates")

    return Rules(payers=payers, default=default, holiday_days=holidays)


def load_rules(path: str, years: Optional[List[int]] = None) -> Rules:
    with open(path, "r", encoding="utf-8") as handle:
        try:
            data = json.load(handle)
        except json.JSONDecodeError as exc:
            raise RulesError(f"{path} is not valid JSON: {exc}") from exc
    return parse_rules(data, years=years)


def builtin_rules(years: Optional[List[int]] = None) -> Rules:
    """The fallback used when no rules file is given: 120 calendar days, every level."""
    span = years or [dt.date.today().year]
    return Rules(
        payers={},
        default=LevelRule(1, 120, "calendar"),
        holiday_days=holiday_set(span),
    )
