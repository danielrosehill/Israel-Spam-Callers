#!/usr/bin/env python3
"""Ingest a Yet Another Call Blocker (YACB) JSON backup into callers.csv.

Usage:
    python scripts/ingest_yacb.py _inbox/CallBlocker_backup_*.json

Dedupes by E.164 number. For numbers already in callers.csv, updates
last_seen to the later of existing vs. export timestamp and increments
call_count by 1 (one tap in YACB == at least one spam call).
"""
from __future__ import annotations

import csv
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
CSV_PATH = REPO / "callers.csv"

FIELDS = [
    "number", "first_seen", "last_seen", "call_count", "category",
    "language", "claimed_identity", "actual_identity", "notes", "source",
]


def to_iso_date(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).date().isoformat()


def load_existing() -> dict[str, dict]:
    if not CSV_PATH.exists():
        return {}
    with CSV_PATH.open() as f:
        return {row["number"]: row for row in csv.DictReader(f)}


def write_csv(rows: dict[str, dict]) -> None:
    ordered = sorted(rows.values(), key=lambda r: r["number"])
    with CSV_PATH.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(ordered)


def ingest(path: Path) -> tuple[int, int]:
    data = json.loads(path.read_text())
    rows = load_existing()
    added = updated = 0
    for entry in data.get("blocked_numbers", []):
        number = entry["phoneNumber"].strip()
        seen = to_iso_date(entry["createdAt"])
        label = (entry.get("label") or "").strip()
        if number in rows:
            row = rows[number]
            row["last_seen"] = max(row["last_seen"], seen)
            row["call_count"] = str(int(row["call_count"] or 0) + 1)
            if label and not row["notes"]:
                row["notes"] = label
            updated += 1
        else:
            rows[number] = {
                "number": number,
                "first_seen": seen,
                "last_seen": seen,
                "call_count": "1",
                "category": "",
                "language": "",
                "claimed_identity": "",
                "actual_identity": "",
                "notes": label,
                "source": "yacb",
            }
            added += 1
    write_csv(rows)
    return added, updated


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__, file=sys.stderr)
        return 2
    total_added = total_updated = 0
    for arg in sys.argv[1:]:
        a, u = ingest(Path(arg))
        total_added += a
        total_updated += u
        print(f"{arg}: +{a} new, ~{u} updated")
    print(f"Total: +{total_added} new, ~{total_updated} updated → {CSV_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
