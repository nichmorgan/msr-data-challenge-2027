#!/usr/bin/env python3
"""Recount inclusion, RQ1, and RQ2 numbers for the paper from the labeled sample CSV."""

from __future__ import annotations

import csv
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
_PRIMARY = _REPO_ROOT / "data" / "labeled_sample.csv"
_FALLBACK = Path(__file__).resolve().parent / "exports" / "argilla_responses.csv"
CSV_PATH = _PRIMARY if _PRIMARY.is_file() else _FALLBACK
EXPECTED_N = 203
HTTP_RE = re.compile(r"^https?://", re.I)


def publisher_key(row: dict[str, str]) -> tuple[str, str]:
    """Return (key, freedom_category) for a yes-tool row."""
    repo = (row.get("repository") or "").strip().rstrip("/")
    licenses = (row.get("licenses") or "").strip()
    cat = (row.get("freedom_category") or "").strip()
    tool = (row.get("tool") or "").strip()

    if HTTP_RE.match(repo):
        key = repo
    elif licenses and licenses.lower() != "not found":
        key = f"vendor:{tool}"
    else:
        key = "unresolved"
        cat = "unresolved"

    if not cat:
        cat = "unresolved"
    if key == "unresolved":
        cat = "unresolved"
    return key, cat


def main() -> int:
    if not CSV_PATH.is_file():
        print(f"missing {CSV_PATH}", file=sys.stderr)
        return 1

    rows = list(csv.DictReader(CSV_PATH.open(newline="", encoding="utf-8")))
    by_record: dict[str, str] = {}
    for r in rows:
        rid = r["record_id"]
        inc = (r.get("included") or "").strip()
        if rid in by_record and by_record[rid] != inc:
            print(f"CONFLICT included for {rid}: {by_record[rid]} vs {inc}", file=sys.stderr)
            return 1
        by_record[rid] = inc

    n = len(by_record)
    if n != EXPECTED_N:
        print(f"N_records={n} expected {EXPECTED_N}", file=sys.stderr)
        return 1

    inclusion = Counter(by_record.values())
    print(f"N_records={n}")
    print(
        "inclusion_by_record: "
        + " ".join(f"{k}={inclusion.get(k, 0)}" for k in (
            "yes", "not_tool", "not_english", "not_skill", "not_plain_text"
        ))
    )

    yes = [r for r in rows if (r.get("included") or "").strip() == "yes" and (r.get("tool") or "").strip()]
    tool_recs: dict[str, set[str]] = defaultdict(set)
    for r in yes:
        tool_recs[r["tool"].strip()].add(r["record_id"])
    freq = sorted(((t, len(s)) for t, s in tool_recs.items()), key=lambda x: (-x[1], x[0].lower()))
    print("rq1_tool_freq:")
    for t, c in freq:
        print(f"{t}\t{c}")
    print(f"rq1_unique_tools={len(freq)}")
    print(f"rq1_yes_records={len({r['record_id'] for r in yes})}")
    print(f"rq1_singleton_tools={sum(1 for _, c in freq if c == 1)}")
    print(f"rq1_multi_tools={sum(1 for _, c in freq if c >= 2)}")

    proj_free: dict[str, str] = {}
    for r in yes:
        key, cat = publisher_key(r)
        if key == "unresolved":
            # each unresolved tool is its own unresolved project
            key = f"unresolved:{(r.get('tool') or '').strip().lower()}"
            cat = "unresolved"
        if key in proj_free and proj_free[key] != cat:
            print(f"CONFLICT freedom for {key}: {proj_free[key]} vs {cat}", file=sys.stderr)
            return 1
        proj_free[key] = cat

    order = [
        "permissive",
        "weak copyleft",
        "strong copyleft",
        "network copyleft",
        "nonfree",
        "unresolved",
    ]
    fc = Counter(proj_free.values())
    for c in fc:
        if c not in order:
            print(f"unexpected category {c!r}", file=sys.stderr)
            return 1
    print(
        "rq2_freedom_by_publisher: "
        + " ".join(f"{k}={fc.get(k, 0)}" for k in order)
    )
    print(f"rq2_unique_publishers={len(proj_free)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
