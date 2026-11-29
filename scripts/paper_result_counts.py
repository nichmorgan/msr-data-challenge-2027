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
_CATEGORIES = _REPO_ROOT / "data" / "tool_categories.csv"
_FALLBACK = Path(__file__).resolve().parent / "exports" / "argilla_responses.csv"
CSV_PATH = _PRIMARY if _PRIMARY.is_file() else _FALLBACK
EXPECTED_CATEGORY_COUNTS = (
    ("domain product", 15),
    ("application framework", 12),
    ("version control", 10),
    ("data tool", 7),
    ("cloud platform", 6),
    ("model client", 6),
    ("browser automation", 4),
    ("operations tool", 4),
    ("build tool", 3),
    ("security tool", 3),
    ("collaboration tool", 2),
    ("language library", 2),
    ("code search", 1),
)
EXPECTED_N = 203
EXPECTED_FREEDOM_TOTALS = {
    "permissive": 44,
    "weak copyleft": 2,
    "strong copyleft": 6,
    "network copyleft": 1,
    "nonfree": 13,
    "unresolved": 11,
}
# Tool names in each freedom-by-category slice. A project that publishes
# two tools contributes both names and still counts as one project.
EXPECTED_STACK_TOOLS = {
    "permissive": {
        "domain product": {
            "aai", "build123d", "kairos", "lansenger-cli", "lansenger-sdk",
            "moltbook-cli", "Q402", "shopify ai toolkit", "Spotify-player",
        },
        "application framework": {
            "@reduxjs/toolkit", "Angular", "Flutter", "Jetpack Compose",
            "WorkManager", "Next.js", "React", "shadcn/ui", "Spring Boot",
            "StyleSeed", "Tailwind CSS",
        },
        "version control": {"GitHub CLI", "tea-cli"},
        "data tool": {"dbt", "DuckDB", "gget", "ggplot2", "Iceberg", "Polaris"},
        "cloud platform": {"azure-sdk-for-js", "Vercel"},
        "model client": {"gemini-cli", "llama-cpp-python"},
        "browser automation": {"Chrome DevTools", "playwright", "puppeteer"},
        "operations tool": {"Docker Compose"},
        "build tool": {"cargo", "clippy", "LLVM"},
        "security tool": {"Impacket", "Mimikatz", "Plaso", "Rubeus"},
        "language library": {"dotnet-channels", "Telethon"},
        "code search": {"ripgrep"},
    },
    "weak copyleft": {
        "application framework": {"Qt"},
        "data tool": {"DESeq2"},
    },
    "strong copyleft": {
        "domain product": {"FarmRTK"},
        "version control": {"git"},
        "data tool": {"EnhancedVolcano", "ggrepel", "matplotlib"},
        "operations tool": {"Ansible Devtools"},
    },
    "network copyleft": {
        "model client": {"codex-webui"},
    },
    "nonfree": {
        "domain product": {"lindy"},
        "application framework": {"SyncFusion Essential Studio"},
        "data tool": {"powerbi", "ScyllaDB"},
        "cloud platform": {"AKS", "Azure", "Firebase"},
        "model client": {"claude-code", "OpenRouter"},
        "operations tool": {"sentry", "SonarCloud"},
        "security tool": {"1Password"},
        "collaboration tool": {"Attio"},
    },
    "unresolved": {
        "domain product": {
            "Blotato", "commcare-connect", "Membrane CLI", "Slotify",
            "terrain-model-generation",
        },
        "data tool": {"Goldsky Compose", "KQL"},
        "browser automation": {"fast-browser-use"},
        "operations tool": {"AppLens"},
        "collaboration tool": {"linear-mcp", "slack-mcp"},
    },
}
HTTP_RE = re.compile(r"^https?://", re.I)
_FIGURE = _REPO_ROOT / "docs" / "paper" / "assets" / "rq2-freedom-groups.tex"
_TOTALS_FIGURE = _REPO_ROOT / "docs" / "paper" / "assets" / "rq2-freedom-totals.tex"
# Global freedom order is the tie-break inside a bar and the legend order.
FREEDOM_DESC = (
    "permissive",
    "nonfree",
    "unresolved",
    "strong copyleft",
    "weak copyleft",
    "network copyleft",
)
FREEDOM_FILL = {
    "permissive": ("blue!75", "blue!50!black"),
    "nonfree": ("red!70", "red!45!black"),
    "unresolved": ("black!40", "black!65"),
    "strong copyleft": ("red!55!yellow", "red!40!black"),
    "weak copyleft": ("green!55!black", "green!35!black"),
    "network copyleft": ("magenta!80", "magenta!45!black"),
}
EXPECTED_BAR_ORDER = (
    "domain product",
    "data tool",
    "application framework",
    "security tool",
    "cloud platform",
    "model client",
    "operations tool",
    "browser automation",
    "build tool",
    "version control",
    "collaboration tool",
    "language library",
    "code search",
)


def _coord(value: float) -> str:
    return f"{value:.2f}".rstrip("0").rstrip(".")


def _bar_slices(
    slice_projects: Counter[tuple[str, str]],
) -> list[tuple[str, list[tuple[str, int]]]]:
    """Category bars and the freedom slices inside them, both descending."""
    freedom_rank = {name: index for index, name in enumerate(FREEDOM_DESC)}
    by_cat: dict[str, dict[str, int]] = defaultdict(dict)
    for (freedom, cat_name), count in slice_projects.items():
        if count:
            by_cat[cat_name][freedom] = count

    def bar_key(cat_name: str) -> tuple[int, int, int, str]:
        counts = by_cat[cat_name]
        return (
            -sum(counts.values()),
            -counts.get("permissive", 0),
            -counts.get("nonfree", 0),
            cat_name,
        )

    bars: list[tuple[str, list[tuple[str, int]]]] = []
    for cat_name in sorted(by_cat, key=bar_key):
        slices = sorted(
            by_cat[cat_name].items(),
            key=lambda item: (-item[1], freedom_rank[item[0]]),
        )
        bars.append((cat_name, slices))
    return bars


def _freedom_chart_tex(bars: list[tuple[str, list[tuple[str, int]]]]) -> str:
    """Horizontal bars, top category first, each slice drawn at its own x offset."""
    # y=1 is the bottom (shortest) bar. y grows toward the longest bar.
    y_of = {cat_name: index for index, (cat_name, _slices) in enumerate(reversed(bars), start=1)}
    labels = [cat_name for cat_name, _slices in reversed(bars)]
    half = 0.28
    lines = [
        "% Generated by scripts/paper_result_counts.py. Do not edit by hand.",
        "\\begin{tikzpicture}",
        "\\begin{axis}[",
        "  scale only axis,",
        "  width=0.58\\columnwidth,",
        "  height=7.6cm,",
        "  xmin=0,",
        "  xmax=18,",
        "  ymin=0.45,",
        "  ymax=13.55,",
        "  xtick={0,5,10,15},",
        "  xlabel={projects},",
        "  ylabel={},",
        "  ytick={1,...,13},",
        "  yticklabels={",
    ]
    lines.extend(f"    {label}," for label in labels)
    lines.extend([
        "  },",
        "  yticklabel style={font=\\scriptsize, anchor=east},",
        "  xticklabel style={font=\\scriptsize},",
        "  clip=false,",
        "  legend style={",
        "    font=\\scriptsize,",
        "    legend columns=2,",
        "    at={(0.5,-0.22)},",
        "    anchor=north,",
        "    draw=none,",
        "    /tikz/every even column/.append style={column sep=0.8em}",
        "  },",
        "  legend cell align=left,",
        "]",
    ])
    for cat_name, slices in bars:
        y = y_of[cat_name]
        x0 = 0
        for freedom, count in slices:
            fill, draw = FREEDOM_FILL[freedom]
            x1 = x0 + count
            lines.append(
                f"\\fill[{fill}, draw={draw}] "
                f"(axis cs:{_coord(x0)},{_coord(y - half)}) rectangle "
                f"(axis cs:{_coord(x1)},{_coord(y + half)});"
            )
            x0 = x1
    lines.append("% Legend follows the global freedom totals, largest first.")
    for freedom in FREEDOM_DESC:
        fill, draw = FREEDOM_FILL[freedom]
        lines.append(f"\\addlegendimage{{fill={fill}, draw={draw}, area legend}}")
        lines.append(f"\\addlegendentry{{{freedom}}}")
    lines.extend([
        "\\end{axis}",
        "\\end{tikzpicture}",
        "",
    ])
    return "\n".join(lines)


def _freedom_totals_tex() -> str:
    """One bar per freedom, longest at the top, colored like the stacked chart."""
    # y=1 is the bottom (smallest) bar.
    labels = list(reversed(FREEDOM_DESC))
    half = 0.32
    lines = [
        "% Generated by scripts/paper_result_counts.py. Do not edit by hand.",
        "\\begin{tikzpicture}",
        "\\begin{axis}[",
        "  scale only axis,",
        "  width=0.62\\columnwidth,",
        "  height=4.6cm,",
        "  xmin=0,",
        "  xmax=48,",
        "  ymin=0.4,",
        "  ymax=6.6,",
        "  xtick={0,10,20,30,40},",
        "  xlabel={projects},",
        "  ylabel={},",
        "  ytick={1,...,6},",
        "  yticklabels={",
    ]
    lines.extend(f"    {label}," for label in labels)
    lines.extend([
        "  },",
        "  yticklabel style={font=\\scriptsize, anchor=east},",
        "  xticklabel style={font=\\scriptsize},",
        "]",
    ])
    for index, freedom in enumerate(labels, start=1):
        fill, draw = FREEDOM_FILL[freedom]
        count = EXPECTED_FREEDOM_TOTALS[freedom]
        lines.append(
            f"\\fill[{fill}, draw={draw}] "
            f"(axis cs:0,{_coord(index - half)}) rectangle "
            f"(axis cs:{count},{_coord(index + half)});"
        )
    lines.extend([
        "\\end{axis}",
        "\\end{tikzpicture}",
        "",
    ])
    return "\n".join(lines)


def _sync_generated(path: Path, text: str) -> int:
    if "--write" in sys.argv:
        path.write_text(text, encoding="utf-8")
    on_disk = path.read_text(encoding="utf-8") if path.is_file() else ""
    if on_disk != text:
        print(f"{path} does not match the sample sort; rerun with --write", file=sys.stderr)
        return 1
    return 0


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

    if not _CATEGORIES.is_file():
        print(f"missing {_CATEGORIES}", file=sys.stderr)
        return 1
    mapping = {
        r["tool"].strip(): r["category"].strip()
        for r in csv.DictReader(_CATEGORIES.open(newline="", encoding="utf-8"))
    }
    taught = set(tool_recs)
    if set(mapping) != taught:
        missing = sorted(taught - set(mapping))
        extra = sorted(set(mapping) - taught)
        print(f"category map mismatch missing={missing} extra={extra}", file=sys.stderr)
        return 1
    cat_recs: dict[str, set[str]] = defaultdict(set)
    for r in yes:
        cat_recs[mapping[r["tool"].strip()]].add(r["record_id"])
    ranked = sorted(cat_recs.items(), key=lambda item: (-len(item[1]), item[0]))
    expected = list(EXPECTED_CATEGORY_COUNTS)
    got = [(name, len(ids)) for name, ids in ranked]
    if got != expected:
        print(f"category counts {got} expected {expected}", file=sys.stderr)
        return 1
    print("rq1_category_skills:")
    for name, count in got:
        print(f"{name}\t{count}")
    print(f"rq1_category_memberships={sum(count for _, count in got)}")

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

    proj_tools: dict[str, set[str]] = defaultdict(set)
    proj_cat: dict[str, str] = {}
    for r in yes:
        key, _free = publisher_key(r)
        if key == "unresolved":
            key = f"unresolved:{(r.get('tool') or '').strip().lower()}"
        tool = r["tool"].strip()
        proj_tools[key].add(tool)
        cat_name = mapping[tool]
        if key in proj_cat and proj_cat[key] != cat_name:
            print(
                f"CONFLICT tool category for {key}: {proj_cat[key]} vs {cat_name}",
                file=sys.stderr,
            )
            return 1
        proj_cat[key] = cat_name

    slice_tools: dict[tuple[str, str], set[str]] = defaultdict(set)
    slice_projects: Counter[tuple[str, str]] = Counter()
    for key, tools in proj_tools.items():
        pair = (proj_free[key], proj_cat[key])
        slice_tools[pair].update(tools)
        slice_projects[pair] += 1

    print("rq2_stack_projects:")
    for freedom in order:
        parts = []
        for cat_name, _skill_n in EXPECTED_CATEGORY_COUNTS:
            n = slice_projects[(freedom, cat_name)]
            if n:
                parts.append(f"{cat_name}={n}")
        total = sum(slice_projects[(freedom, cat_name)] for cat_name, _n in EXPECTED_CATEGORY_COUNTS)
        print(f"{freedom}\t{total}\t" + " ".join(parts))
        if total != EXPECTED_FREEDOM_TOTALS[freedom]:
            print(
                f"freedom total {freedom}={total} expected {EXPECTED_FREEDOM_TOTALS[freedom]}",
                file=sys.stderr,
            )
            return 1
        expected_slices = EXPECTED_STACK_TOOLS[freedom]
        got_cats = {cat_name for (got_freedom, cat_name) in slice_tools if got_freedom == freedom}
        if got_cats != set(expected_slices):
            print(
                f"slice categories for {freedom}: {sorted(got_cats)} expected {sorted(expected_slices)}",
                file=sys.stderr,
            )
            return 1
        for cat_name, expected_tools in expected_slices.items():
            got_tools = slice_tools[(freedom, cat_name)]
            if got_tools != expected_tools:
                print(
                    f"slice tools {freedom} / {cat_name}: {sorted(got_tools)} expected {sorted(expected_tools)}",
                    file=sys.stderr,
                )
                return 1

    bars = _bar_slices(slice_projects)
    got_order = tuple(cat_name for cat_name, _slices in bars)
    if got_order != EXPECTED_BAR_ORDER:
        print(f"bar order {got_order} expected {EXPECTED_BAR_ORDER}", file=sys.stderr)
        return 1
    by_name = dict(bars)
    if by_name["domain product"] != [
        ("permissive", 8),
        ("unresolved", 5),
        ("nonfree", 1),
        ("strong copyleft", 1),
    ]:
        print(f"domain product slices {by_name['domain product']}", file=sys.stderr)
        return 1
    if by_name["cloud platform"][:2] != [("nonfree", 3), ("permissive", 2)]:
        print(f"cloud platform slices {by_name['cloud platform']}", file=sys.stderr)
        return 1
    print("rq2_bar_order:")
    for cat_name, slices in bars:
        parts = " ".join(f"{freedom}={count}" for freedom, count in slices)
        print(f"{cat_name}\t{sum(count for _freedom, count in slices)}\t{parts}")

    chart = _freedom_chart_tex(bars)
    if _sync_generated(_FIGURE, chart):
        return 1
    if _sync_generated(_TOTALS_FIGURE, _freedom_totals_tex()):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
