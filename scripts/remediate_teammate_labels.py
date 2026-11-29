"""Apply the teammate-label decisions to exports/argilla_responses.csv.

Local CSV only. Idempotent. Does not add tool rows.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

EXPORTS_DIR = Path(__file__).resolve().parent / "exports"
CSV_PATH = EXPORTS_DIR / "argilla_responses.csv"
DECISION_LOG_PATH = EXPORTS_DIR / "decision_log.csv"
DECISION_LOG_COLUMNS = (
    "record_id",
    "annotator_username",
    "tool",
    "included",
    "decision_reason",
    "decision_snippet",
)

ANNOTATOR_COLS = (
    "annotator_included",
    "annotator_tool",
    "annotator_owner",
    "annotator_repository",
)
DECISION_COLS = ("decision_reason", "decision_snippet")
NEW_COLS = ANNOTATOR_COLS + DECISION_COLS


def _blank(value) -> bool:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return True
    return str(value).strip() == ""


def _text(value) -> str:
    if _blank(value):
        return ""
    return str(value).strip()


def _prefix_mask(df: pd.DataFrame, prefix: str) -> pd.Series:
    return df["record_id"].astype(str).str.startswith(prefix)


def _snapshot_annotator(df: pd.DataFrame) -> None:
    mapping = {
        "annotator_included": "included",
        "annotator_tool": "tool",
        "annotator_owner": "owner",
        "annotator_repository": "repository",
    }
    for dest, src in mapping.items():
        missing = df[dest].map(_blank)
        df.loc[missing, dest] = df.loc[missing, src]


def _clear_tools(df: pd.DataFrame, mask: pd.Series) -> None:
    for col in ("tool", "owner", "repository"):
        df.loc[mask, col] = ""


def _set_decision(df: pd.DataFrame, mask: pd.Series, reason: str, snippet: str) -> None:
    df.loc[mask, "decision_reason"] = reason
    df.loc[mask, "decision_snippet"] = snippet


def _match_tool(df: pd.DataFrame, prefix: str, tool: str) -> pd.Series:
    named = df["annotator_tool"].map(_text).str.casefold().eq(tool.casefold()) | df[
        "tool"
    ].map(_text).str.casefold().eq(tool.casefold())
    return _prefix_mask(df, prefix) & named


def _not_tool(df: pd.DataFrame, prefix: str, reason: str, snippet: str) -> None:
    mask = _prefix_mask(df, prefix)
    df.loc[mask, "included"] = "not_tool"
    _clear_tools(df, mask)
    _set_decision(df, mask, reason, snippet)


def _collapse_not_tool(df: pd.DataFrame, prefix: str, reason: str, snippet: str) -> pd.DataFrame:
    idx = df.index[_prefix_mask(df, prefix)].tolist()
    if not idx:
        raise SystemExit(f"missing record {prefix}")
    keep = idx[0]
    df.loc[keep, "included"] = "not_tool"
    _clear_tools(df, df.index == keep)
    for col in ANNOTATOR_COLS:
        df.loc[keep, col] = ""
    _set_decision(df, df.index == keep, reason, snippet)
    return df.drop(index=idx[1:])


def _clear_named(df: pd.DataFrame, prefix: str, tools: list[str], reason: str, snippet: str) -> None:
    mask = pd.Series(False, index=df.index)
    for tool in tools:
        mask = mask | _match_tool(df, prefix, tool)
    _clear_tools(df, mask)
    _set_decision(df, mask, reason, snippet)


def _keep(
    df: pd.DataFrame,
    prefix: str,
    tool: str,
    reason: str,
    snippet: str,
    owner: str | None = None,
    repository: str | None = None,
    rename: str | None = None,
) -> None:
    mask = _match_tool(df, prefix, tool)
    df.loc[mask, "included"] = "yes"
    df.loc[mask, "response_status"] = "submitted"
    if rename is not None:
        df.loc[mask, "tool"] = rename
    if owner is not None:
        df.loc[mask, "owner"] = owner
    if repository is not None:
        df.loc[mask, "repository"] = repository
    _set_decision(df, mask, reason, snippet)


def _promote(
    df: pd.DataFrame,
    prefix: str,
    tool: str,
    owner: str,
    repository: str,
    reason: str,
    snippet: str,
) -> None:
    mask = _prefix_mask(df, prefix)
    df.loc[mask, "response_status"] = "submitted"
    df.loc[mask, "included"] = "yes"
    df.loc[mask, "tool"] = tool
    df.loc[mask, "owner"] = owner
    df.loc[mask, "repository"] = repository
    _set_decision(df, mask, reason, snippet)


def remediate(df: pd.DataFrame) -> pd.DataFrame:
    for col in NEW_COLS:
        if col not in df.columns:
            df[col] = ""
    _snapshot_annotator(df)

    _not_tool(
        df,
        "28906610",
        "Forming durable task commitments is a workflow, not a product; labeled tool nd i is a garbled span.",
        "Use when a formed task needs durable human-approved meaning, completion obligations, evidence claims",
    )
    _not_tool(
        df,
        "190a0a8f",
        "Core subject is rewriting changed code for clarity; git is only how the diff is obtained.",
        "Review recently modified code (from git diff) and simplify it for clarity and maintainability",
    )
    _not_tool(
        df,
        "390c7a89",
        "PDE is the simulation domain, not a product. The body names no solver or mesh library. Bash is only in allowed-tools.",
        "No external dependencies (uses stdlib)",
    )
    _not_tool(
        df,
        "fff3fbb6",
        "Git only names the commit range. The skill then dispatches a code-reviewer subagent.",
        "Dispatch code-reviewer subagent",
    )
    _not_tool(
        df,
        "50b4aee4",
        "Core subject is a pre-commit bug review; Go is the codebase language, not the taught product.",
        "Pre-commit bug review. Analyzes the staged diff across multiple parallel passes to find logic bugs",
    )
    _not_tool(
        df,
        "31756730",
        "Core subject is measuring performance baselines, not teaching bash.",
        "Performance baseline and comparison — measure execution time, import time, peak memory, and complexity",
    )
    _keep(
        df,
        "77567899",
        "OpenRouter",
        "Skill teaches second opinions via OpenRouter. Stripe owns OpenRouter, and the team GitHub repos are SDKs rather than the service source.",
        "Get second opinions from competing AI models (OpenAI, Google, MoonshotAI) via OpenRouter",
        owner="Stripe Inc.",
        repository="none",
    )
    _clear_named(
        df,
        "77567899",
        ["bash"],
        "Shell is only how the council script is run.",
        "Get second opinions from competing AI models (OpenAI, Google, MoonshotAI) via OpenRouter",
    )
    df = _collapse_not_tool(
        df,
        "10bf6dcd",
        "Core subject is setting up pi-side-agents, not teaching bash, git, or the GitHub CLI.",
        "Initialize or update setup for pi-side-agents (running asynchronous agents spawned/controlled from main session)",
    )
    _keep(
        df,
        "6747406b",
        "vercel",
        "Skill teaches the Vercel CLI.",
        "Deploy and manage Vercel projects via CLI",
    )
    _clear_named(
        df,
        "6747406b",
        ["bash", "npm"],
        "npm i -g vercel is install scaffolding, not a taught product.",
        "npm i -g vercel",
    )
    _keep(
        df,
        "a859f7b6",
        "GitHub CLI",
        "Skill teaches how to open a pull request.",
        "Use when opening a pull request on the tinyhat repo.",
    )
    _keep(
        df,
        "a859f7b6",
        "git",
        "Skill teaches how to open a pull request.",
        "Use when opening a pull request on the tinyhat repo.",
    )
    _clear_named(
        df,
        "a859f7b6",
        ["bash"],
        "Shell is incidental to the PR steps.",
        "Use when opening a pull request on the tinyhat repo.",
    )
    _keep(
        df,
        "f395c701",
        "e Attio C",
        "Core product is Attio CRM; the span text was garbled. Attio does not publish the CRM source.",
        "Automate Attio CRM operations -- search records, query contacts and companies",
        owner="Attio",
        repository="none",
        rename="Attio",
    )
    garbled = _prefix_mask(df, "c55fc3a1") & df["annotator_tool"].map(_text).str.startswith("---")
    _clear_tools(df, garbled)
    _set_decision(
        df,
        garbled,
        "Frontmatter text was stored as the tool name.",
        "open PRs across Ansible Devtools repos, dependency updates, SonarCloud quality gates",
    )
    _clear_named(
        df,
        "c55fc3a1",
        ["bash"],
        "Bash is not a product this guardian skill teaches.",
        "open PRs across Ansible Devtools repos, dependency updates, SonarCloud quality gates",
    )
    _keep(
        df,
        "c55fc3a1",
        "Ansible Devtools",
        "Guardian checks Ansible Devtools repositories. The package source is ansible/ansible-dev-tools.",
        "open PRs across Ansible Devtools repos, dependency updates, SonarCloud quality gates",
        owner="Ansible",
        repository="https://github.com/ansible/ansible-dev-tools",
    )
    _keep(
        df,
        "c55fc3a1",
        "SonarCloud",
        "SonarCloud is the hosted quality-gate product. sonarqube is a different product, so the repository stays none.",
        "open PRs across Ansible Devtools repos, dependency updates, SonarCloud quality gates",
        owner="SonarSource",
        repository="none",
    )
    _keep(
        df,
        "cff3ae04",
        "Rubeus",
        "Rubeus is a taught pass-the-ticket tool. Benjamin Delpy is Mimikatz's author, not Rubeus's.",
        "Pass-the-Ticket (PtT) is a lateral movement technique that uses stolen Kerberos tickets",
        owner="GhostPack",
    )
    _not_tool(
        df,
        "a37366fc",
        "Core subject is updating project docs before commit, not teaching git.",
        "Update Lightfriend documentation and create commit",
    )
    _keep(
        df,
        "33772fa4",
        "gget",
        "Skill teaches the gget CLI. The public project is scverse/gget.",
        "Fast CLI/Python queries to 20+ bioinformatics databases.",
        owner="scverse",
        repository="https://github.com/scverse/gget",
    )
    _clear_named(
        df,
        "33772fa4",
        ["uv", "pip", "bash"],
        "Install tooling is collateral to gget.",
        "Fast CLI/Python queries to 20+ bioinformatics databases.",
    )
    _keep(
        df,
        "8031e43a",
        "Jetpack Compose",
        "Skill teaches Compose UI architecture. Compose source is in Google's androidx repository. The annotator had swapped this with Kotlin.",
        "Authoritative rules and patterns for structuring Jetpack Compose UI",
        owner="Google",
        repository="https://github.com/androidx/androidx",
    )
    _clear_named(
        df,
        "8031e43a",
        ["kotlin"],
        "Kotlin is the language, not the taught product.",
        "Authoritative rules and patterns for structuring Jetpack Compose UI",
    )
    _keep(
        df,
        "240a6026",
        "Membrane CLI",
        "The labeled andrewrgarcia/membrane-cli URL is not the product, and @membranehq/cli has no public source repository.",
        "Requires network access and a valid Membrane account",
        owner="Membrane",
        repository="none",
    )
    _promote(
        df,
        "cffa0e08",
        "Telethon",
        "Lonami",
        "https://codeberg.org/Lonami/Telethon",
        "Skill teaches Telegram search through an authorized Telethon session.",
        "Search public Telegram channels and groups by keyword using an already-authorized Telethon session",
    )
    _promote(
        df,
        "6a808b36",
        "Spring Boot",
        "Spring",
        "https://github.com/spring-projects/spring-boot",
        "Skill looks up the latest Spring Boot version.",
        "Guide for finding the latest stable version of Spring Boot and related Spring ecosystem versions",
    )
    _promote(
        df,
        "4bb0922e",
        "Chrome DevTools",
        "Google",
        "https://github.com/ChromeDevTools/chrome-devtools-mcp",
        "Skill teaches web-performance analysis through Chrome DevTools MCP.",
        "Analyzes web performance using Chrome DevTools MCP.",
    )
    _promote(
        df,
        "bc26c369",
        "AKS",
        "Microsoft",
        "none",
        "Skill bootstraps Azure Kubernetes Service. github.com/Azure/AKS is an issues tracker, not the service source.",
        "Orchestrates the full mandatory AKS setup in one pass",
    )

    casino = _prefix_mask(df, "d7f4d99c")
    df.loc[casino, "annotator_included"] = "not_english"
    df.loc[casino, "included"] = "not_tool"
    _clear_tools(df, casino)
    _set_decision(
        df,
        casino,
        "Body is English. Core subject is architecture design, not a product tool. Kong, Redis, PostgreSQL, Ignite, and Cloudflare are collateral.",
        "Delegate to `technical-director`.",
    )
    vue = _prefix_mask(df, "dbb471fb")
    df.loc[vue, "included"] = "not_english"
    df.loc[vue, "response_status"] = "discarded"
    _clear_tools(df, vue)
    for col in ("annotator_tool", "annotator_owner", "annotator_repository"):
        df.loc[vue, col] = ""
    _set_decision(
        df,
        vue,
        "Body is Spanish, so not_english stands. Vue, Pinia, and Vue Router were cleared because an exclusion does not keep tools.",
        "Guía de patrones core para Vue 3",
    )
    df, dropped = _fix_license_rows(df)
    return df, dropped


def _empty_yes(df: pd.DataFrame, prefix: str) -> pd.Series:
    included = df["included"].map(_text).eq("yes")
    empty_tool = df["tool"].map(_blank)
    return _prefix_mask(df, prefix) & included & empty_tool


def _log_frame(df: pd.DataFrame, mask: pd.Series) -> pd.DataFrame:
    rows = df.loc[mask].copy()
    named = rows["annotator_tool"].map(_text)
    rows["tool"] = named.where(named.ne(""), rows["tool"])
    return rows.loc[:, list(DECISION_LOG_COLUMNS)]


def _fix_license_rows(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Drop checked empty-tool rows and correct product repository URLs."""
    drop_specs = [
        ("77567899", lambda s: s.str.casefold().eq("bash")),
        ("6747406b", lambda s: s.str.casefold().isin(["bash", "npm"])),
        ("33772fa4", lambda s: s.str.casefold().isin(["uv", "pip", "bash"])),
        ("a859f7b6", lambda s: s.str.casefold().eq("bash")),
        ("8031e43a", lambda s: s.str.casefold().eq("kotlin")),
        ("c55fc3a1", lambda s: s.str.casefold().eq("bash") | s.str.startswith("---")),
    ]
    dropped_parts: list[pd.DataFrame] = []
    for prefix, match in drop_specs:
        mask = _empty_yes(df, prefix) & match(df["annotator_tool"].map(_text))
        if mask.any():
            dropped_parts.append(_log_frame(df, mask))
            df = df.loc[~mask].copy()

    compose = df["tool"].map(_text).eq("Docker Compose")
    df.loc[compose, "repository"] = "https://github.com/docker/compose"
    _set_decision(
        df,
        compose,
        "Stripped a trailing parenthesis from the Docker Compose repository URL.",
        "https://github.com/docker/compose",
    )

    duck = df["tool"].map(_text).eq("DuckDB")
    df.loc[duck, "repository"] = "https://github.com/duckdb/duckdb"
    _set_decision(
        df,
        duck,
        "https://github.com/duckdb is the organization. The product tree is duckdb/duckdb.",
        "https://github.com/duckdb/duckdb",
    )

    git = df["included"].map(_text).eq("yes") & df["tool"].map(_text).str.casefold().eq("git")
    df.loc[git, "owner"] = "Git"
    df.loc[git, "repository"] = "https://github.com/git/git"
    df.loc[git, "tool"] = "git"
    _set_decision(
        df,
        git,
        "Use https://github.com/git/git as the product source for the license file.",
        "https://github.com/git/git",
    )

    dropped = (
        pd.concat(dropped_parts, ignore_index=True)
        if dropped_parts
        else pd.DataFrame(columns=list(DECISION_LOG_COLUMNS))
    )
    return df, dropped


def _write_decision_log(df: pd.DataFrame, extra: pd.DataFrame) -> pd.DataFrame:
    """Write reasons to the internal log and return the labeling table without them."""
    has_reason = ~df["decision_reason"].map(_blank)
    parts = [df.loc[has_reason, list(DECISION_LOG_COLUMNS)], extra]
    if DECISION_LOG_PATH.exists():
        parts.append(pd.read_csv(DECISION_LOG_PATH))
    log = pd.concat(parts, ignore_index=True)
    log = log.drop_duplicates(
        subset=["record_id", "annotator_username", "tool", "included", "decision_reason"]
    )
    log.to_csv(DECISION_LOG_PATH, index=False)
    return df.drop(columns=list(DECISION_COLS))


def main() -> None:
    df = pd.read_csv(CSV_PATH)
    before = len(df)
    out, dropped = remediate(df)
    labeled = _write_decision_log(out, dropped)
    labeled.to_csv(CSV_PATH, index=False)
    print(
        f"Wrote {CSV_PATH}: {before} -> {len(labeled)} rows; "
        f"dropped {len(dropped)}; decision log {DECISION_LOG_PATH}"
    )


if __name__ == "__main__":
    main()
