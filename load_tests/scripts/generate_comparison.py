#!/usr/bin/env python3
"""Combine Locust stats CSVs into a per-request, per-user comparison CSV."""

import csv
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
LEVELS = (10, 20, 30, 50, 100, 250)
FIELDS = (
    "API",
    "Users",
    "Requests",
    "Failures",
    "Failure %",
    "Average ms",
    "Median ms",
    "P95 ms",
    "P99 ms",
    "Min ms",
    "Max ms",
    "RPS",
)


def value(row, *keys):
    for key in keys:
        if key in row and row[key] != "":
            return row[key]
    return ""


def main():
    rows = []
    missing = []
    for users in LEVELS:
        path = REPORTS / f"test_{users}_users_stats.csv"
        if not path.exists():
            missing.append(str(path))
            continue
        with path.open(newline="", encoding="utf-8") as source:
            for row in csv.DictReader(source):
                name = row.get("Name", "")
                if not name or name == "Aggregated":
                    continue
                total = int(value(row, "Request Count") or 0)
                failures = int(value(row, "Failure Count") or 0)
                rows.append(
                    {
                        "API": name,
                        "Users": users,
                        "Requests": total,
                        "Failures": failures,
                        "Failure %": round(failures * 100 / total, 2) if total else 0,
                        "Average ms": value(row, "Average Response Time"),
                        "Median ms": value(row, "Median Response Time"),
                        "P95 ms": value(row, "95%"),
                        "P99 ms": value(row, "99%"),
                        "Min ms": value(row, "Min Response Time"),
                        "Max ms": value(row, "Max Response Time"),
                        "RPS": value(row, "Requests/s"),
                    }
                )

    if missing:
        print("Missing stats CSVs:", *missing, sep="\n  ", file=sys.stderr)
        return 1
    destination = REPORTS / "comparison.csv"
    with destination.open("w", newline="", encoding="utf-8") as output:
        writer = csv.DictWriter(output, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    print(f"Wrote {destination} ({len(rows)} request-level rows)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
