"""Write the sample denial list and payer rules used in the README.

Dates are built from today so the demo always shows a live spread of expired,
due-soon and open windows. Run this from the repo root:

    python3 examples/make_example.py
"""

from __future__ import annotations

import csv
import datetime as dt
import json
import pathlib

HERE = pathlib.Path(__file__).resolve().parent

RULES = {
    "default": {"days": 120, "basis": "calendar"},
    "holidays": "us_federal",
    "payers": {
        "Aetna": {
            "levels": [
                {"level": 1, "days": 180, "basis": "calendar"},
                {"level": 2, "days": 60, "basis": "business"},
            ]
        },
        "UnitedHealthcare": {
            "levels": [
                {"level": 1, "days": 90, "basis": "calendar"},
                {"level": 2, "days": 45, "basis": "calendar"},
                {"level": 3, "days": 30, "basis": "business"},
            ]
        },
        "Blue Shield": {
            "levels": [{"level": 1, "days": 365, "basis": "calendar"}]
        },
        "Cigna": {
            "levels": [
                {"level": 1, "days": 60, "basis": "calendar"},
                {"level": 2, "days": 30, "basis": "business"},
            ]
        },
        "Medicaid": {
            "levels": [{"level": 1, "days": 90, "basis": "calendar"}]
        },
    },
}

# claim_id, payer, days before today the denial landed, amount, reason, owner,
# days before today the payer decided (blank if no decision yet), level filed
ROWS = [
    ("CLM-40118", "Aetna", 205, "1,480.00", "CO-197", "Priya", "", ""),
    ("CLM-40122", "Aetna", 172, "920.50", "CO-16", "Priya", "", ""),
    ("CLM-40131", "UnitedHealthcare", 96, "2,340.00", "CO-27", "Arun", "", ""),
    ("CLM-40137", "UnitedHealthcare", 78, "640.00", "CO-45", "Arun", "", ""),
    ("CLM-40144", "Blue Shield", 300, "3,120.75", "CO-197", "Meera", "", ""),
    ("CLM-40149", "Blue Shield", 120, "780.00", "PR-1", "Meera", "", ""),
    ("CLM-40155", "Cigna", 65, "1,050.00", "CO-16", "Karthik", "", ""),
    ("CLM-40160", "Cigna", 40, "415.25", "CO-197", "Karthik", "", ""),
    ("CLM-40166", "Medicaid", 88, "1,890.00", "CO-27", "Priya", "", ""),
    ("CLM-40171", "Medicaid", 30, "230.00", "CO-45", "Priya", "", ""),
    ("CLM-40178", "UnitedHealthcare", 150, "1,275.00", "CO-197", "Arun", 40, "1"),
    ("CLM-40183", "Aetna", 190, "560.00", "CO-16", "Priya", 25, "1"),
    ("CLM-40190", "Cigna", 120, "1,730.00", "CO-27", "Karthik", 55, "2"),
    ("CLM-40195", "Blue Shield", 240, "2,015.00", "CO-197", "Meera", 15, "1"),
]


def main() -> None:
    today = dt.date.today()

    with (HERE / "denials.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(
            ["claim_id", "payer", "denial_date", "amount", "reason", "owner", "decision_date", "level_filed"]
        )
        for claim_id, payer, days_ago, amount, reason, owner, decided, level in ROWS:
            denial = today - dt.timedelta(days=days_ago)
            decision = (today - dt.timedelta(days=decided)).isoformat() if decided else ""
            writer.writerow(
                [claim_id, payer, denial.isoformat(), amount, reason, owner, decision, level]
            )

    with (HERE / "rules.json").open("w", encoding="utf-8") as handle:
        json.dump(RULES, handle, indent=2)
        handle.write("\n")

    print(f"wrote {HERE / 'denials.csv'} ({len(ROWS)} denials)")
    print(f"wrote {HERE / 'rules.json'} ({len(RULES['payers'])} payers)")


if __name__ == "__main__":
    main()
