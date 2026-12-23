"""Turn a denial list into appeal deadlines, days left and status."""

from __future__ import annotations

import csv
import datetime as dt
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Sequence

from .holidays import add_business_days, add_calendar_days, business_days_between
from .rules import Rules, builtin_rules

DATE_FORMATS = ("%Y-%m-%d", "%m/%d/%Y", "%d/%m/%Y", "%Y/%m/%d", "%m-%d-%Y")

STATUS_ORDER = {"expired": 0, "due_today": 1, "due_soon": 2, "open": 3, "final": 4}

REQUIRED_COLUMNS = ("claim_id", "payer", "denial_date")
OPTIONAL_COLUMNS = ("amount", "reason", "owner", "decision_date", "level_filed", "note")


class DenialsError(ValueError):
    """Raised when the denial list cannot be read."""


def parse_date(value: str) -> dt.date:
    text = (value or "").strip()
    if not text:
        raise ValueError("empty date")
    for fmt in DATE_FORMATS:
        try:
            return dt.datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"unrecognised date {text!r}")


def parse_amount(value: str) -> float:
    text = (value or "").strip().replace(",", "").replace("$", "")
    if not text:
        return 0.0
    if text.startswith("(") and text.endswith(")"):
        text = "-" + text[1:-1]
    return float(text)


@dataclass
class Deadline:
    claim_id: str
    payer: str
    denial_date: dt.date
    level: int
    anchor: dt.date
    anchor_kind: str
    days_allowed: int
    basis: str
    rule_source: str
    deadline: dt.date
    days_left: int
    status: str
    amount: float = 0.0
    reason: str = ""
    owner: str = ""
    decision_date: Optional[dt.date] = None
    note: str = ""
    business_days_left: Optional[int] = None

    @property
    def over(self) -> bool:
        return self.status == "expired"

    def days_text(self) -> str:
        if self.status == "expired":
            return f"{-self.days_left} late"
        if self.days_left == 0:
            return "today"
        return f"{self.days_left} left"


@dataclass
class Report:
    deadlines: List[Deadline] = field(default_factory=list)
    problems: List[str] = field(default_factory=list)
    as_of: dt.date = field(default_factory=dt.date.today)
    soon_days: int = 14

    def by_status(self) -> Dict[str, List[Deadline]]:
        groups: Dict[str, List[Deadline]] = {}
        for item in self.deadlines:
            groups.setdefault(item.status, []).append(item)
        return groups

    def counts(self) -> Dict[str, int]:
        groups = self.by_status()
        return {key: len(value) for key, value in groups.items()}

    def at_risk(self) -> float:
        """Money on denials that are still appealable (open or due soon)."""
        return sum(item.amount for item in self.deadlines if item.status in ("open", "due_soon", "due_today"))

    def lost(self) -> float:
        return sum(item.amount for item in self.deadlines if item.status == "expired")

    def sorted_deadlines(self) -> List[Deadline]:
        return sorted(self.deadlines, key=lambda d: (STATUS_ORDER.get(d.status, 9), d.deadline, d.claim_id))

    def owners(self) -> List[str]:
        seen = []
        for item in self.deadlines:
            if item.owner and item.owner not in seen:
                seen.append(item.owner)
        return sorted(seen)


def compute(
    row: Dict[str, str],
    rules: Rules,
    as_of: dt.date,
    soon_days: int = 14,
) -> Deadline:
    claim_id = (row.get("claim_id") or "").strip()
    payer = (row.get("payer") or "").strip()
    denial_date = parse_date(row.get("denial_date", ""))
    amount = parse_amount(row.get("amount", ""))
    reason = (row.get("reason") or "").strip()
    owner = (row.get("owner") or "").strip()
    note = (row.get("note") or "").strip()

    decision_date: Optional[dt.date] = None
    raw_decision = (row.get("decision_date") or "").strip()
    if raw_decision:
        decision_date = parse_date(raw_decision)

    level_filed = 1
    raw_level = (row.get("level_filed") or "").strip()
    if raw_level:
        try:
            level_filed = int(float(raw_level))
        except ValueError as exc:
            raise DenialsError(f"{claim_id}: level_filed is not a number: {raw_level!r}") from exc
        if level_filed < 0:
            raise DenialsError(f"{claim_id}: level_filed must not be negative")

    if decision_date is not None:
        level = level_filed + 1
        anchor = decision_date
        anchor_kind = "decision"
    else:
        level = max(level_filed, 1)
        anchor = denial_date
        anchor_kind = "denial"

    rule, source = rules.rule_for(payer, level)
    if rule.basis == "business":
        deadline = add_business_days(anchor, rule.days, rules.holiday_days)
    else:
        deadline = add_calendar_days(anchor, rule.days)

    days_left = (deadline - as_of).days
    if days_left < 0:
        status = "expired"
    elif days_left == 0:
        status = "due_today"
    elif days_left <= soon_days:
        status = "due_soon"
    else:
        status = "open"

    payer_rule = rules.payer(payer)
    if decision_date is not None and rules.is_final(payer, level):
        status = "final"
        note = note or f"{payer_rule.name} has no level {level}; nothing further to file"

    business_left: Optional[int] = None
    if rule.basis == "business" and days_left >= 0:
        business_left = business_days_between(as_of, deadline, rules.holiday_days)

    return Deadline(
        claim_id=claim_id,
        payer=payer,
        denial_date=denial_date,
        level=level,
        anchor=anchor,
        anchor_kind=anchor_kind,
        days_allowed=rule.days,
        basis=rule.basis,
        rule_source=source,
        deadline=deadline,
        days_left=days_left,
        status=status,
        amount=amount,
        reason=reason,
        owner=owner,
        decision_date=decision_date,
        note=note,
        business_days_left=business_left,
    )


def read_rows(path: str) -> List[Dict[str, str]]:
    with open(path, "r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise DenialsError(f"{path} is empty")
        fields = [name.strip().lower() for name in reader.fieldnames]
        missing = [name for name in REQUIRED_COLUMNS if name not in fields]
        if missing:
            raise DenialsError(
                f"{path} is missing column(s): {', '.join(missing)}. "
                f"Needed: {', '.join(REQUIRED_COLUMNS)}"
            )
        rows = []
        for raw in reader:
            row = {(key or "").strip().lower(): (value or "") for key, value in raw.items()}
            if not any(value.strip() for value in row.values()):
                continue
            rows.append(row)
        return rows


def build_report(
    rows: Iterable[Dict[str, str]],
    rules: Optional[Rules] = None,
    as_of: Optional[dt.date] = None,
    soon_days: int = 14,
) -> Report:
    as_of = as_of or dt.date.today()
    rows = list(rows)
    years = sorted({row_date.year for row_date in _years(rows)} | {as_of.year})
    active_rules = rules or builtin_rules(years)
    if not active_rules.holiday_days and any(
        active_rules.rule_for(row.get("payer", ""), 1)[0].basis == "business" for row in rows
    ):
        from .holidays import holiday_set

        active_rules = Rules(active_rules.payers, active_rules.default, holiday_set(years))

    report = Report(as_of=as_of, soon_days=soon_days)
    for row in rows:
        label = (row.get("claim_id") or "").strip() or "(no claim id)"
        try:
            report.deadlines.append(compute(row, active_rules, as_of, soon_days))
        except (DenialsError, ValueError) as exc:
            report.problems.append(f"{label}: {exc}")
    return report


def _years(rows: Sequence[Dict[str, str]]) -> List[dt.date]:
    out = []
    for row in rows:
        for key in ("denial_date", "decision_date"):
            try:
                out.append(parse_date(row.get(key, "")))
            except ValueError:
                continue
    return out
