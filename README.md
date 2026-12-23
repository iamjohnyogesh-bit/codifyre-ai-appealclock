# appealclock

**Know which appeals are about to time out, before they do.**

A denial list and a payer rule file go in. Out comes every appeal deadline: the date, how many days are left, which ones are already late, and where the money sits. Text, JSON, CSV for a calendar, or a single-file dashboard.

Built by **Codifyre AI**. Python 3.9+, standard library only.

---

## Why

Denial work dies in the gap between "we got the denial" and "we filed the appeal". Every payer counts differently: 180 calendar days from the denial, 60 business days from the decision, 90 days for level 1 and 45 for level 2. Spreadsheets hide that until payroll or a write-off shows it. appealclock makes the clock explicit, and makes the closed windows loud.

## Quickstart

```bash
git clone https://github.com/iamjohnyogesh-bit/codifyre-ai-appealclock.git
cd codifyre-ai-appealclock

python3 examples/make_example.py
python3 -m appealclock examples/denials.csv --rules examples/rules.json
```

```
appealclock 1.0.0  as of 2026-12-23
14 denials: 3 expired, 0 due today, 4 due in 14 days, 5 open, 2 final
at risk $9,831.50  already late $4,870.00

claim        payer          lvl anchor     deadline   days       status
-----------------------------------------------------------------------
CLM-40118    Aetna            1 2026-06-01 2026-11-28 25 late    expired
CLM-40131    UnitedHealthca   1 2026-09-18 2026-12-17 6 late     expired
CLM-40155    Cigna            1 2026-10-19 2026-12-18 5 late     expired
CLM-40166    Medicaid         1 2026-09-26 2026-12-25 2 left     due soon
CLM-40178    UnitedHealthca   2 2026-11-13 2026-12-28 5 left     due soon
...
```

The sample dates are built from today, so the spread of expired, due-soon and open windows is always live.

Dashboard, one self-contained file:

```bash
python3 -m appealclock examples/denials.csv --rules examples/rules.json --html report.html
```

Light by default, dark with the toggle, choice remembered in the browser.

Calendar import:

```bash
python3 -m appealclock examples/denials.csv --rules examples/rules.json --format csv > appeals.csv
```

## The denial list

A CSV with three required columns. Anything else is carried through.

| column | required | meaning |
| --- | --- | --- |
| `claim_id` | yes | your claim or denial id |
| `payer` | yes | payer name, matched against the rules file |
| `denial_date` | yes | when the denial landed: `YYYY-MM-DD`, `MM/DD/YYYY`, `YYYY/MM/DD` |
| `amount` | no | dollars at risk; commas and `$` are fine, `(500.00)` reads as negative |
| `reason` | no | CARC/RARC or your own code |
| `owner` | no | who is working it |
| `decision_date` | no | when the payer decided the level already filed |
| `level_filed` | no | which level that decision belongs to (default 1) |

A row with `decision_date` is on the next level, and its clock starts at the decision, not the original denial. That is the whole point: level 2 is usually a shorter, business-day window.

## The rules file

```json
{
  "default": {"days": 120, "basis": "calendar"},
  "holidays": "us_federal",
  "payers": {
    "Aetna": {
      "levels": [
        {"level": 1, "days": 180, "basis": "calendar"},
        {"level": 2, "days": 60, "basis": "business"}
      ]
    },
    "Cigna": {"days": 45, "basis": "calendar"}
  }
}
```

- `basis` is `calendar` or `business`. Business days skip weekends and holidays, and the holiday set is US federal, with the usual Saturday-to-Friday and Sunday-to-Monday observance.
- `holidays` can be `"us_federal"` or your own list of `YYYY-MM-DD` dates.
- A payer with `levels` gets exactly those levels. A payer with a flat rule (no `levels`) uses that window at every level, which is how most single-level policies read.
- A payer that is not listed, or a level the payer does not name, falls back to `default`. Each deadline says which one it used (`rule_source`: `payer` or `default`).
- No rules file at all: 120 calendar days, every level.

## What the statuses mean

| status | meaning |
| --- | --- |
| `expired` | the window has closed; the appeal is gone unless the payer grants an exception |
| `due_today` | the deadline is the as-of date |
| `due_soon` | inside `--soon` days (default 14) |
| `open` | outside the due-soon window |
| `final` | the payer's rules name no further level after the one already decided |

## Options

```
appealclock DENIALS.csv
  --rules PATH        payer windows as JSON (default: 120 calendar days)
  --as-of YYYY-MM-DD  measure from this date instead of today
  --soon N            days that count as due soon (default 14)
  --format text|json|csv
  --html PATH         also write the dashboard
  --fail-on-expired   exit 1 if any window has closed
  --quiet             no stdout (pair with --html)
  --version
```

Exit codes: `0` fine, `1` expired windows found with `--fail-on-expired`, `2` bad input.

Nightly check, so a closed window is never a surprise:

```bash
python3 -m appealclock denials.csv --rules rules.json --fail-on-expired --quiet --html appeals.html
```

## What it does not do

appealclock does the date arithmetic on the rules you give it. It does not know your payer contracts, state prompt-pay statutes or the exceptions a payer might grant, and it cannot tell you whether an appeal is clinically worth filing. It is a clock, not a lawyer: keep the rules file owned by someone who reads the contracts, and treat an `expired` line as a question for a human, not a final write-off.

## Layout

```
appealclock/
  holidays.py   US federal holidays, business-day arithmetic
  rules.py      rules file parsing, payer matching, fallback
  clock.py      denial rows to deadlines, statuses, totals
  render.py     text, JSON, CSV, single-file HTML dashboard
  cli.py        the command line
tests/          101 tests
examples/       make_example.py writes the sample denials and rules
```

## Tests

```bash
python3 -m unittest discover -s tests -t .
```

101 tests: holiday observance and business-day walks, rules parsing and fallback, level chaining from decisions, status boundaries, CSV reading and its error messages, every renderer, and the CLI including exit codes.

## License

MIT, Copyright (c) 2026 Yogesh Ramasubbu.
