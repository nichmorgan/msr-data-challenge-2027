"""Normalize same-product names and write one license finding file per source repository.

Does not edit argilla_responses.csv. The merge step does that.
"""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path
from urllib.parse import quote

import httpx
import pandas as pd

ROOT = Path(__file__).resolve().parent
CSV_PATH = ROOT / "exports" / "argilla_responses.csv"
FINDINGS = ROOT / "exports" / "license_findings"

KNOWN_SPDX = {
    "MIT",
    "Apache-2.0",
    "GPL-2.0",
    "GPL-2.0-only",
    "GPL-2.0-or-later",
    "GPL-3.0",
    "GPL-3.0-only",
    "GPL-3.0-or-later",
    "LGPL-2.1",
    "LGPL-2.1-only",
    "LGPL-2.1-or-later",
    "LGPL-3.0",
    "LGPL-3.0-only",
    "LGPL-3.0-or-later",
    "BSD-2-Clause",
    "BSD-3-Clause",
    "BSL-1.0",
    "MPL-2.0",
    "AGPL-3.0",
    "AGPL-3.0-only",
    "AGPL-3.0-or-later",
    "Unlicense",
    "ISC",
    "0BSD",
    "Zlib",
    "Artistic-2.0",
    "CC0-1.0",
    "EPL-2.0",
    "EUPL-1.2",
}


def _text(value) -> str:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return ""
    return str(value).strip()


def normalize(df: pd.DataFrame) -> pd.DataFrame:
    tool = df["tool"].map(_text)
    owner = df["owner"].map(_text)
    repo = df["repository"].map(_text)
    included = df["included"].map(_text)
    yes = included.eq("yes") & tool.ne("")

    cli = yes & repo.eq("https://github.com/cli/cli") & tool.str.casefold().isin(["gh", "github cli"])
    df.loc[cli, "tool"] = "GitHub CLI"
    df.loc[cli, "owner"] = "GitHub"

    flutter = yes & repo.eq("https://github.com/flutter/flutter") & tool.str.casefold().eq("flutter")
    df.loc[flutter, "tool"] = "Flutter"
    df.loc[flutter, "owner"] = "Flutter"

    vercel = yes & repo.eq("https://github.com/vercel/vercel") & tool.str.casefold().eq("vercel")
    df.loc[vercel, "tool"] = "Vercel"
    df.loc[vercel, "owner"] = "Vercel"

    cargo = yes & repo.eq("https://github.com/rust-lang/cargo") & tool.str.casefold().eq("cargo")
    df.loc[cargo, "owner"] = "The Rust Foundation"

    gemini = yes & repo.eq("https://github.com/google-gemini/gemini-cli") & tool.eq("gemini-cli")
    df.loc[gemini, "owner"] = "Google"

    nextjs = yes & repo.eq("https://github.com/vercel/next.js") & tool.eq("Next.js")
    df.loc[nextjs, "owner"] = "Vercel"
    return df


def _slug(target: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9._-]+", "_", target)
    return slug[:180]


def _write(target: str, licenses: str, files: str, freedom: str, note: str) -> None:
    FINDINGS.mkdir(parents=True, exist_ok=True)
    body = (
        f"target: {target}\n"
        f"licenses: {licenses}\n"
        f"license_files: {files}\n"
        f"freedom: {freedom}\n"
        f"note: {note}\n"
    )
    (FINDINGS / f"{_slug(target)}.txt").write_text(body, encoding="utf-8")


def _gh(path: str):
    result = subprocess.run(["gh", "api", path], capture_output=True, text=True)
    if result.returncode != 0:
        return None
    return json.loads(result.stdout)


def _github(url: str) -> None:
    match = re.match(r"https://github.com/([^/]+)/([^/]+)/?$", url)
    if not match:
        _write(url, "not found", "", "not compared", "URL is not a GitHub repository root.")
        return
    owner, repo = match.group(1), match.group(2)
    license_doc = _gh(f"repos/{owner}/{repo}/license")
    contents = _gh(f"repos/{owner}/{repo}/contents/")
    files: list[str] = []
    if isinstance(contents, list):
        for item in contents:
            name = str(item.get("name", ""))
            if re.match(r"(?i)(license|licence|copying|unlicense)", name):
                html = item.get("html_url") or ""
                if html:
                    files.append(html)
    spdx = ""
    html = ""
    if isinstance(license_doc, dict):
        info = license_doc.get("license") or {}
        spdx = str(info.get("spdx_id") or "")
        html = str(license_doc.get("html_url") or "")
        if html and html not in files:
            files.insert(0, html)
    if spdx and spdx not in {"NOASSERTION", "NONE", ""}:
        freedom = "unchanged" if spdx in KNOWN_SPDX else "not compared"
        _write(
            url,
            spdx,
            "; ".join(files),
            freedom,
            "GitHub license API matched this SPDX id against its template set.",
        )
        return
    if files:
        _write(
            url,
            "not found",
            "; ".join(files),
            "not compared",
            "A license file is present but it did not match a known template.",
        )
        return
    _write(url, "not found", "", "not compared", "No LICENSE or COPYING file found at the repository root.")


def _forge_license(api_contents: str, file_url_prefix: str, target: str, note_host: str) -> None:
    try:
        response = httpx.get(api_contents, timeout=30, follow_redirects=True)
        response.raise_for_status()
        items = response.json()
    except Exception as exc:
        _write(target, "not found", "", "not compared", f"{note_host} listing failed: {exc}")
        return
    files = []
    names = []
    if isinstance(items, list):
        for item in items:
            name = str(item.get("name") or item.get("path") or "")
            if re.match(r"(?i)(license|licence|copying|unlicense)", name.split("/")[-1]):
                path = item.get("html_url") or item.get("download_url") or ""
                if not path and file_url_prefix:
                    path = file_url_prefix + name
                files.append(path or name)
                names.append(name)
    if not files:
        _write(target, "not found", "", "not compared", f"No LICENSE or COPYING file at the {note_host} root.")
        return
    _write(
        target,
        "not found",
        "; ".join(files),
        "not compared",
        f"Found {', '.join(names)} on {note_host}; the file was not matched to a template from here.",
    )


def write_repo_findings(urls: list[str]) -> None:
    for url in urls:
        if "github.com" in url:
            _github(url)
        elif url.startswith("https://codeberg.org/"):
            rest = url.removeprefix("https://codeberg.org/").strip("/")
            _forge_license(
                f"https://codeberg.org/api/v1/repos/{rest}/contents/",
                "",
                url,
                "Codeberg",
            )
        elif url.startswith("https://gitea.com/"):
            rest = url.removeprefix("https://gitea.com/").strip("/")
            _forge_license(
                f"https://gitea.com/api/v1/repos/{rest}/contents/",
                "",
                url,
                "Gitea",
            )
        elif url.startswith("https://gitlab.com/"):
            rest = url.removeprefix("https://gitlab.com/").strip("/")
            _forge_license(
                f"https://gitlab.com/api/v4/projects/{quote(rest, safe='')}/repository/tree",
                f"https://gitlab.com/{rest}/-/blob/HEAD/",
                url,
                "GitLab",
            )
        else:
            _write(url, "not found", "", "not compared", "No reader for this host.")
        print("wrote", url)


def main() -> None:
    df = pd.read_csv(CSV_PATH)
    df = normalize(df)
    df.to_csv(CSV_PATH, index=False)
    yes = df[df["included"].map(_text).eq("yes") & df["tool"].map(_text).ne("")]
    urls = sorted(
        {
            _text(value)
            for value in yes["repository"]
            if _text(value).casefold() not in {"", "none"}
        }
    )
    write_repo_findings(urls)
    print(f"normalized CSV and wrote {len(urls)} repository findings")


if __name__ == "__main__":
    main()
