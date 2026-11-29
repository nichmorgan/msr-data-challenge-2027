"""Apply freedom_scores.csv to taught-tool rows. One category per license name."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent
CSV_PATH = ROOT / "exports" / "argilla_responses.csv"
SCORES_PATH = ROOT / "exports" / "freedom_scores.csv"

RANK = {
    "permissive": 0,
    "weak copyleft": 1,
    "strong copyleft": 2,
    "network copyleft": 3,
    "nonfree": 4,
}


def text(value) -> str:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return ""
    return str(value).strip()


def split_cell(value: str) -> list[str]:
    if not value or value.casefold() == "not found":
        return []
    return [part.strip() for part in value.split(";") if part.strip()]


def main() -> None:
    scores = pd.read_csv(SCORES_PATH)
    by_name = {text(row.license_name): row for row in scores.itertuples(index=False)}
    df = pd.read_csv(CSV_PATH)
    categories: list[str] = []
    justifications: list[str] = []

    for row in df.itertuples(index=False):
        if text(row.included) != "yes" or not text(row.tool):
            categories.append("")
            justifications.append("")
            continue
        names = split_cell(text(row.licenses))
        links = split_cell(text(row.license_links))
        if not names:
            categories.append("")
            justifications.append("")
            continue
        parts = []
        for index, name in enumerate(names):
            score = by_name.get(name)
            if score is None:
                raise SystemExit(f"unscored license: {name}")
            link = links[index] if index < len(links) else ""
            parts.append((name, score, link))
        if len(parts) == 1:
            name, score, link = parts[0]
            categories.append(score.category)
            justifications.append(
                f"{name}: {score.category}. {score.justification} Reference: {score.reference}"
                + (f" Text: {link}" if link and link != score.reference else "")
            )
            continue
        if text(row.tool) == "Qt":
            rule = "choice"
            chosen = next(
                item
                for item in parts
                if item[0] == "GNU Lesser General Public License version 2.1"
            )
        else:
            rule = "together"
            chosen = max(parts, key=lambda item: RANK[item[1].category])
        categories.append(chosen[1].category)
        detail = "; ".join(
            f"{name} ({score.category}; {score.reference})" for name, score, _link in parts
        )
        if rule == "choice":
            why = (
                "The commercial grant is optional. The recipient may choose the LGPL, "
                "so the group is weak copyleft rather than nonfree. "
                "BSD and the FDL cover other files and are not alternatives for the whole library."
            )
        else:
            why = "The licenses cover parts of one distribution, so the group is the most restrictive part."
        justifications.append(f"{why} Chosen: {chosen[0]} ({chosen[1].category}). Parts: {detail}")

    df["freedom_category"] = categories
    df["freedom_justification"] = justifications
    df.to_csv(CSV_PATH, index=False)
    print(f"Wrote {CSV_PATH}")


if __name__ == "__main__":
    main()
