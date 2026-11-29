"""Apply local, content-based conflict remediations to exports/argilla_responses.csv.

Does not write to Argilla or the Hub. Idempotent.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

EXPORTS_DIR = Path(__file__).resolve().parent / "exports"
CSV_PATH = EXPORTS_DIR / "argilla_responses.csv"

CASINO_ID = "d7f4d99c47aa20730024a756101ec29de2bbcf2e"
VUE_ID = "dbb471fbba74a43cee2c89b82824cf831fd79f6b"

EMPTY_TOOL_COLS = {"tool": "", "owner": "", "repository": ""}


def remediate(df: pd.DataFrame) -> pd.DataFrame:
    frames: list[pd.DataFrame] = []

    for record_id, group in df.groupby("record_id", sort=False):
        if record_id == CASINO_ID:
            row = group.iloc[0].copy()
            row["response_status"] = "submitted"
            row["included"] = "not_tool"
            for col, val in EMPTY_TOOL_COLS.items():
                row[col] = val
            frames.append(pd.DataFrame([row]))
        elif record_id == VUE_ID:
            row = group.iloc[0].copy()
            row["response_status"] = "discarded"
            row["included"] = "not_english"
            for col, val in EMPTY_TOOL_COLS.items():
                row[col] = val
            frames.append(pd.DataFrame([row]))
        else:
            frames.append(group)

    out = pd.concat(frames, ignore_index=True)
    # Preserve original column order
    return out[df.columns.tolist()]


def main() -> None:
    df = pd.read_csv(CSV_PATH)
    before_casino = int((df["record_id"] == CASINO_ID).sum())
    before_vue = int((df["record_id"] == VUE_ID).sum())
    out = remediate(df)
    out.to_csv(CSV_PATH, index=False)
    after_casino = int((out["record_id"] == CASINO_ID).sum())
    after_vue = int((out["record_id"] == VUE_ID).sum())
    print(
        f"Wrote {CSV_PATH}: casino {before_casino}->{after_casino} rows, "
        f"vue {before_vue}->{after_vue} rows, total {len(df)}->{len(out)}"
    )


if __name__ == "__main__":
    main()
