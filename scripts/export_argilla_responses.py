"""Export submitted and discarded Argilla responses from the Hub snapshot to CSV.

One output row per tool (response metadata duplicated). Span offsets are discarded;
only labeled text is kept, merged with manual_details by mark order.
"""

from __future__ import annotations

import io
import json
import os
import shutil
from pathlib import Path

import httpx
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from dotenv import load_dotenv
from huggingface_hub import hf_hub_url

load_dotenv(Path(__file__).resolve().parent / ".env")

ANNOTATORS = {
    "3f5b867b-08dd-4393-abfe-08ff078e5c5f": {
        "username": "nichmorgan",
        "name": "Morgan Nicholson",
    },
    "b32c57ba-e9c5-4426-8785-13414decc357": {
        "username": "sBodenhemier",
        "name": "Samuel Bodenhemier",
    },
    "4242c482-8aa0-45cd-82ea-c41d5a69ce9e": {
        "username": "sullivanap",
        "name": "Aidan Sullivan",
    },
}

EXPORTS_DIR = Path(__file__).resolve().parent / "exports"
OUT_PATH = EXPORTS_DIR / "argilla_responses.csv"
CONTENT_DIR = EXPORTS_DIR / "content"
PARQUET_NAME = "data/train-00000-of-00001.parquet"

COLUMNS = [
    "record_id",
    "_server_id",
    "response_status",
    "annotator_username",
    "annotator_name",
    "included",
    "tool",
    "owner",
    "repository",
    "repo_full_name",
    "path",
    "file_sha",
    "content_path",
]


def _as_list(value) -> list:
    if value is None:
        return []
    if isinstance(value, float) and np.isnan(value):
        return []
    if hasattr(value, "tolist"):
        value = value.tolist()
    if isinstance(value, list):
        return value
    return [value]


def _scalar(value) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and np.isnan(value):
        return ""
    if hasattr(value, "tolist"):
        value = value.tolist()
    if isinstance(value, list):
        if len(value) == 1:
            return "" if value[0] is None else str(value[0])
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def _normalize_field(value: str | None) -> str:
    if value is None:
        return ""
    text = str(value).strip()
    if text.lower() == "none":
        return "none"
    return text


def _span_texts(mentions, content: str) -> tuple[list[str], list[str], list[str]]:
    """Ordered tool / publisher / repository texts from spans (no offsets)."""
    tools: list[str] = []
    publishers: list[str] = []
    repositories: list[str] = []

    for item in _as_list(mentions):
        candidates = [item]
        if isinstance(item, (list, np.ndarray)):
            candidates = list(item)
        for span in candidates:
            if not isinstance(span, dict):
                continue
            label = span.get("label")
            start = span.get("start")
            end = span.get("end")
            text = span.get("value")
            if text is None and start is not None and end is not None:
                text = content[int(start) : int(end)]
            text = _normalize_field("" if text is None else str(text))
            if not text:
                continue
            if label == "tool":
                tools.append(text)
            elif label == "publisher":
                publishers.append(text)
            elif label == "repository":
                repositories.append(text)
    return tools, publishers, repositories


def _parse_manual_lines(manual: str) -> list[tuple[str, str, str]]:
    lines: list[tuple[str, str, str]] = []
    for raw in str(manual).splitlines():
        if not raw.strip():
            continue
        parts = [p.strip() for p in raw.split("|")]
        while len(parts) < 3:
            parts.append("")
        tool, owner, repository = parts[0], parts[1], parts[2]
        # Trailing junk after a third pipe (e.g. "...url|") becomes ignored.
        lines.append(
            (
                _normalize_field(tool),
                _normalize_field(owner),
                _normalize_field(repository),
            )
        )
    return lines


def _merge_tools(
    mentions,
    content: str,
    manual: str,
) -> list[tuple[str, str, str]]:
    tools, publishers, repositories = _span_texts(mentions, content)
    manuals = _parse_manual_lines(manual)
    n = max(len(tools), len(manuals), len(publishers), len(repositories))
    if n == 0:
        return [("", "", "")]

    merged: list[tuple[str, str, str]] = []
    for i in range(n):
        tool = tools[i] if i < len(tools) else ""
        owner = publishers[i] if i < len(publishers) else ""
        repository = repositories[i] if i < len(repositories) else ""
        if i < len(manuals):
            m_tool, m_owner, m_repo = manuals[i]
            if not tool:
                tool = m_tool
            if not owner:
                owner = m_owner
            if not repository:
                repository = m_repo
        merged.append((tool, owner, repository))
    return merged


def _content_relpath(record_id: str) -> str:
    return f"content/{record_id}.md"


def _write_content(record_id: str, content: str) -> str:
    rel = _content_relpath(record_id)
    path = EXPORTS_DIR / rel
    path.write_text(content, encoding="utf-8")
    return rel


def _load_parquet() -> pd.DataFrame:
    repo = os.getenv("HF_DATASET_ID") or "nichmorgan/gitskills-msr27"
    token = os.getenv("HF_TOKEN")
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    url = hf_hub_url(repo_id=repo, filename=PARQUET_NAME, repo_type="dataset")
    response = httpx.get(url, headers=headers, follow_redirects=True, timeout=180)
    response.raise_for_status()
    return pq.read_table(io.BytesIO(response.content)).to_pandas()


def export_rows(df: pd.DataFrame) -> list[dict]:
    rows: list[dict] = []
    written: set[str] = set()

    for i in range(len(df)):
        content = "" if df["content"].iloc[i] is None else str(df["content"].iloc[i])
        statuses = [str(s) for s in _as_list(df["included.responses.status"].iloc[i])]
        users = [str(u) for u in _as_list(df["included.responses.users"].iloc[i])]
        included = _as_list(df["included.responses"].iloc[i])
        mentions = _as_list(df["mentions.responses"].iloc[i])
        manuals = _as_list(df["manual_details.responses"].iloc[i])
        record_id = _scalar(df["id"].iloc[i])

        for j, status in enumerate(statuses):
            if status not in {"submitted", "discarded"}:
                continue
            user_id = users[j] if j < len(users) else ""
            annotator = ANNOTATORS.get(user_id, {"username": user_id, "name": user_id})
            inc = included[j] if j < len(included) else None
            ment = mentions[j] if j < len(mentions) else None
            manual = manuals[j] if j < len(manuals) else None
            if isinstance(manual, float) and np.isnan(manual):
                manual = ""
            elif manual is None:
                manual = ""
            else:
                manual = str(manual)

            if record_id not in written:
                content_path = _write_content(record_id, content)
                written.add(record_id)
            else:
                content_path = _content_relpath(record_id)

            base = {
                "record_id": record_id,
                "_server_id": _scalar(df["_server_id"].iloc[i]),
                "response_status": status,
                "annotator_username": annotator["username"],
                "annotator_name": annotator["name"],
                "included": "" if inc is None else str(inc),
                "repo_full_name": _scalar(df["metadata.repo_full_name"].iloc[i]),
                "path": _scalar(df["metadata.path"].iloc[i]),
                "file_sha": _scalar(df["metadata.file_sha"].iloc[i]),
                "content_path": content_path,
            }
            for tool, owner, repository in _merge_tools(ment, content, manual):
                rows.append(
                    {
                        **base,
                        "tool": tool,
                        "owner": owner,
                        "repository": repository,
                    }
                )
    return rows


def main() -> None:
    df = _load_parquet()
    if CONTENT_DIR.exists():
        shutil.rmtree(CONTENT_DIR)
    CONTENT_DIR.mkdir(parents=True, exist_ok=True)
    rows = export_rows(df)
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows, columns=COLUMNS).to_csv(OUT_PATH, index=False)
    submitted = sum(1 for r in rows if r["response_status"] == "submitted")
    discarded = sum(1 for r in rows if r["response_status"] == "discarded")
    print(
        f"Wrote {len(rows)} rows ({submitted} submitted-status, {discarded} discarded-status) "
        f"to {OUT_PATH}; {len(list(CONTENT_DIR.glob('*.md')))} content files"
    )


if __name__ == "__main__":
    main()
