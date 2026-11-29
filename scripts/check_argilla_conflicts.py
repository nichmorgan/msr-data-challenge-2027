"""Scan exports/argilla_responses.csv for usual status/included conflicts."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

EXPORTS_DIR = Path(__file__).resolve().parent / "exports"
IN_PATH = EXPORTS_DIR / "argilla_responses.csv"
OUT_PATH = EXPORTS_DIR / "conflicts.csv"

OUT_COLUMNS = [
    "rule",
    "record_id",
    "annotator_username",
    "response_status",
    "included",
    "tool",
    "owner",
    "repository",
    "content_path",
]


def _nonempty(series: pd.Series) -> pd.Series:
    return series.fillna("").astype(str).str.strip() != ""


def find_conflicts(df: pd.DataFrame) -> pd.DataFrame:
    included = df["included"].fillna("").astype(str)
    status = df["response_status"].fillna("").astype(str)
    tool_present = _nonempty(df["tool"])
    group_has_tool = tool_present.groupby(
        [df["record_id"], df["annotator_username"]]
    ).transform("any")

    # submitted + exclusion labels is schema-valid; do not flag it.
    # An empty tool row is fine when another row of the same response has a tool.
    masks = {
        "discarded_yes": (status == "discarded") & (included == "yes"),
        "exclusion_with_tool": (included != "yes") & tool_present,
        "yes_missing_tool": (included == "yes") & ~tool_present & ~group_has_tool,
    }

    rows: list[dict] = []
    for rule, mask in masks.items():
        for _, row in df.loc[mask].iterrows():
            rows.append(
                {
                    "rule": rule,
                    "record_id": row.get("record_id", ""),
                    "annotator_username": row.get("annotator_username", ""),
                    "response_status": row.get("response_status", ""),
                    "included": row.get("included", ""),
                    "tool": row.get("tool", ""),
                    "owner": row.get("owner", ""),
                    "repository": row.get("repository", ""),
                    "content_path": row.get("content_path", ""),
                }
            )
    return pd.DataFrame(rows, columns=OUT_COLUMNS)


def main() -> None:
    df = pd.read_csv(IN_PATH)
    conflicts = find_conflicts(df)
    EXPORTS_DIR.mkdir(parents=True, exist_ok=True)
    conflicts.to_csv(OUT_PATH, index=False)
    counts = conflicts["rule"].value_counts() if len(conflicts) else pd.Series(dtype=int)
    print(f"Wrote {len(conflicts)} conflict rows to {OUT_PATH}")
    for rule in ("discarded_yes", "exclusion_with_tool", "yes_missing_tool"):
        print(f"  {rule}: {int(counts.get(rule, 0))}")


if __name__ == "__main__":
    main()
