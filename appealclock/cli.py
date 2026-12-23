"""Command line: appealclock denials.csv --rules rules.json."""

from __future__ import annotations

import argparse
import datetime as dt
import sys
from typing import List, Optional

from . import __version__
from .clock import DenialsError, build_report, parse_date, read_rows
from .render import build_html, render_csv, render_json, render_text
from .rules import Rules, RulesError, builtin_rules, load_rules


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="appealclock",
        description="Payer appeal deadlines from a denial list: deadline, days left, what is late.",
    )
    parser.add_argument("denials", help="CSV with claim_id, payer, denial_date (amount, reason, owner, decision_date, level_filed optional)")
    parser.add_argument("--rules", help="JSON file with payer appeal windows (default: 120 calendar days, every level)")
    parser.add_argument("--as-of", dest="as_of", help="Date to measure from, YYYY-MM-DD (default: today)")
    parser.add_argument("--soon", type=int, default=14, help="Days that count as due soon (default: 14)")
    parser.add_argument("--format", choices=("text", "json", "csv"), default="text", help="Output format (default: text)")
    parser.add_argument("--html", dest="html_path", help="Also write a single-file HTML dashboard here")
    parser.add_argument("--fail-on-expired", action="store_true", help="Exit 1 if any appeal window has closed")
    parser.add_argument("--quiet", action="store_true", help="Print nothing on stdout (use with --html)")
    parser.add_argument("--version", action="version", version=f"appealclock {__version__}")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        as_of = parse_date(args.as_of) if args.as_of else dt.date.today()
    except ValueError:
        parser.error(f"--as-of is not a date: {args.as_of!r}")

    if args.soon < 0:
        parser.error("--soon must not be negative")

    try:
        rows = read_rows(args.denials)
    except (OSError, DenialsError) as exc:
        print(f"appealclock: {exc}", file=sys.stderr)
        return 2

    rules: Rules
    try:
        if args.rules:
            years = sorted({as_of.year, as_of.year + 1, as_of.year - 1})
            rules = load_rules(args.rules, years=years)
        else:
            rules = builtin_rules([as_of.year, as_of.year + 1])
    except (OSError, RulesError) as exc:
        print(f"appealclock: {exc}", file=sys.stderr)
        return 2

    report = build_report(rows, rules=rules, as_of=as_of, soon_days=args.soon)

    if not args.quiet:
        if args.format == "json":
            print(render_json(report))
        elif args.format == "csv":
            sys.stdout.write(render_csv(report))
        else:
            print(render_text(report))

    if args.html_path:
        with open(args.html_path, "w", encoding="utf-8") as handle:
            handle.write(build_html(report, source=args.denials))
        if not args.quiet:
            print(f"\nwrote {args.html_path}", file=sys.stderr)

    for problem in report.problems:
        print(f"appealclock: skipped row - {problem}", file=sys.stderr)

    expired = [item for item in report.deadlines if item.status == "expired"]
    if args.fail_on_expired and expired:
        print(
            f"appealclock: {len(expired)} appeal window(s) already closed", file=sys.stderr
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
