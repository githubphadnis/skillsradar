#!/usr/bin/env python3
"""Skill radar v2: discover and score agent-skills repositories on GitHub.

Read-only discovery companion to frameworks/adopt.py and frameworks/scorecard.py.
Prints a markdown report to stdout by default; --write updates docs/RADAR.md.
Stdlib only. Network is GitHub REST via urllib unless --fixtures is given.

Search queries (all use stars:>=min-stars and pushed:>=since unless noted):
  q1  topic:agent-skills                              sort updated
  q2  topic:opencode-skills                           sort updated
  q3  topic:claude-skills                             sort updated
  q4  "agent skills" in:name,description              sort stars

Defaults: min stars 15, since 180 days, limit 25. Enrichment fetches the git
tree for every non-registry candidate sequentially (not only a top N).

Gates (no points; payload emits scoring_version 2 and candidate licence_status
and skill_md_status fields):
  SKILL.md   only candidates with skill_md_status "verified" are emitted;
             "none" and "unverified" are excluded and counted under skipped.
  licence    licence_status "pass" for ALLOWED_LICENCES (MIT, Apache-2.0,
             BSD-2-Clause, BSD-3-Clause, ISC, 0BSD, CC-BY-4.0, CC0-1.0,
             Unlicense); "review" for weak copyleft (MPL-2.0, LGPL-*,
             CC-BY-SA-*); "blocked" for everything else including GPL/AGPL,
             unknown, and missing. No licence points or flags.
  registry   exact repo matches stay in in_registry (not ranked); token or
             adopted-skill overlap on non-registry candidates adds the
             informational flag overlap:<id> only (no points, no exclusion).

Scoring signals (verified candidates only, max 75; reasons mirror the chips):
  skill      verified SKILL.md +35 ("SKILL.md +35").
  stars      >=1000 +20, >=250 +12, >=75 +6, else 0.
  freshness  pushed <=30d +10, <=90d +5, else 0 (GitHub pushed date, not a
             meaningful-commit check; missing pushed_at scores 0, no stale flag).
  multi      >=2 SKILL.md paths or >=1 script file +10 ("multi-skill pack").
  Not scored: opencode mention, skill terms, topics, stack, registry overlap.

Sort: (-score, -stars, full_name.lower()); --limit applies after sort.
Exit codes: 0 ok, 1 bad registry/config/fixture, 2 argparse usage, 3 rate limited
(partial report), 4 no candidates and at least one hard source error.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Mapping

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent
DEFAULT_REGISTRY = HERE / "registry.json"
DEFAULT_OUT = REPO_ROOT / "docs" / "RADAR.md"
API = "https://api.github.com"
TIMEOUT_SECONDS = 20
USER_AGENT = "oc-baseline-radar"

ALLOWED_LICENCES = {
    "MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "ISC",
    "0BSD", "CC-BY-4.0", "CC0-1.0", "Unlicense",
}
WEAK_COPYLEFT_EXACT = {"MPL-2.0"}
WEAK_COPYLEFT_PREFIXES = ("LGPL-", "CC-BY-SA-")
STACK_TOKENS = (
    "react", "tailwind", "next.js", "nextjs", "vue", "django",
    "rails", "swift", "flutter", "android", "ios",
)
SCRIPT_SUFFIXES = (".sh", ".py", ".js", ".cjs", ".mjs", ".ts")
STOPWORDS = {
    "skill", "skills", "agent", "agents", "claude",
    "opencode", "ai", "llm", "code",
}
QUERY_IDS = ("q1", "q2", "q3", "q4")
SOURCE_SORTS = {"q1": "updated", "q2": "updated", "q3": "updated", "q4": "stars"}
SHA40_RE = re.compile(r"^[0-9a-f]{40}$")

Fetch = Callable[[str, dict], tuple[int, Mapping[str, str], bytes]]


class RadarError(Exception):
    """Bad registry, fixtures or CLI configuration (exit 1)."""


class FetchError(Exception):
    """Per-request network/HTTP/JSON failure."""


class RateLimitError(Exception):
    """GitHub rate limit hit; carry reset header for the warning."""

    def __init__(self, reset: str, url: str):
        super().__init__(f"rate limit hit ({url}); reset at {reset}")
        self.reset = reset


def default_fetch(url: str, headers: dict) -> tuple[int, dict, bytes]:
    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            return response.status, dict(response.headers.items()), response.read()
    except urllib.error.HTTPError as exc:
        body = exc.read() if exc.fp is not None else b""
        return exc.code, dict(exc.headers.items()) if exc.headers else {}, body


def github_headers(token: str | None = None) -> dict:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": USER_AGENT,
        "X-GitHub-Api-Version": "2022-11-28",
    }
    token = token if token is not None else os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def fetch_json(fetch: Fetch, url: str, headers: dict):
    try:
        status, raw_headers, body = fetch(url, headers)
    except FetchError:
        raise
    except OSError as exc:
        raise FetchError(f"network error: {exc}") from exc
    if isinstance(body, str):
        body = body.encode("utf-8")
    body = body or b""
    lower_headers = {str(k).lower(): str(v) for k, v in (raw_headers or {}).items()}
    lowered = body.lower()
    if status in (403, 429) and (
        lower_headers.get("x-ratelimit-remaining") == "0"
        or b"rate limit" in lowered
    ):
        raise RateLimitError(lower_headers.get("x-ratelimit-reset", "unknown"), url)
    if status < 200 or status >= 300:
        raise FetchError(f"HTTP {status} for {url}")
    try:
        return json.loads(body.decode("utf-8")) if body else {}
    except (ValueError, UnicodeDecodeError) as exc:
        raise FetchError(f"invalid JSON from {url}") from exc


# --------------------------------------------------------------------------- queries

def build_queries(min_stars: int, since: str) -> list[dict]:
    return [
        {"id": "q1", "query": f"topic:agent-skills stars:>={min_stars} pushed:>={since}",
         "sort": "updated"},
        {"id": "q2", "query": f"topic:opencode-skills stars:>={min_stars} pushed:>={since}",
         "sort": "updated"},
        {"id": "q3", "query": f"topic:claude-skills stars:>={min_stars} pushed:>={since}",
         "sort": "updated"},
        {"id": "q4",
         "query": f'"agent skills" in:name,description '
                  f"stars:>={min_stars} pushed:>={since}",
         "sort": "stars"},
    ]


def select_queries(queries: list[dict], sources: str) -> list[dict]:
    if sources == "all":
        return list(queries)
    wanted = [part.strip() for part in sources.split(",") if part.strip()]
    if not wanted:
        raise RadarError("--sources must be 'all' or a comma list of q1,q2,q3,q4")
    unknown = [part for part in wanted if part not in QUERY_IDS]
    if unknown:
        raise RadarError(f"unknown source id(s): {', '.join(unknown)}")
    lookup = {q["id"]: q for q in queries}
    seen = set()
    selected = []
    for qid in wanted:
        if qid not in seen:
            seen.add(qid)
            selected.append(lookup[qid])
    return selected


def search_url(query: str, sort: str) -> str:
    params = {"q": query, "sort": sort, "order": "desc", "per_page": "100", "page": "1"}
    encoded = urllib.parse.urlencode(params, quote_via=urllib.parse.quote, safe=":")
    return f"{API}/search/repositories?{encoded}"


# --------------------------------------------------------------------------- normalization

def normalize_repo_url(url: str | None) -> str:
    if not url:
        return ""
    cleaned = str(url).strip().lower().rstrip("/")
    if cleaned.endswith(".git"):
        cleaned = cleaned[:-4].rstrip("/")
    return cleaned


def normalize_licence(item: dict) -> str:
    lic = item.get("license")
    spdx = lic.get("spdx_id") if isinstance(lic, dict) else None
    if not spdx or str(spdx).upper() in ("NOASSERTION", "NONE"):
        return "unknown"
    return str(spdx)


def licence_status(licence: str) -> str:
    if licence in ALLOWED_LICENCES:
        return "pass"
    if licence in WEAK_COPYLEFT_EXACT or licence.startswith(WEAK_COPYLEFT_PREFIXES):
        return "review"
    return "blocked"


def tokenize(text: str) -> list[str]:
    return [tok for tok in re.split(r"[^a-z0-9]+", (text or "").lower()) if tok]


def normalize_name(name: str) -> str:
    return "-".join(tokenize(name))


def detect_stack(text: str) -> bool:
    lowered = (text or "").lower()
    for token in STACK_TOKENS:
        pattern = r"(?<![a-z0-9])" + re.escape(token) + r"(?![a-z0-9])"
        if re.search(pattern, lowered):
            return True
    return False


def normalize_item(item: dict, source_id: str, today: date) -> dict:
    full_name = str(item.get("full_name") or "").strip()
    name = str(item.get("name") or full_name.rsplit("/", 1)[-1]).strip()
    description = str(item.get("description") or "")
    topics = sorted(str(t) for t in (item.get("topics") or []))
    url = normalize_repo_url(item.get("html_url")) or normalize_repo_url(
        f"https://github.com/{full_name}" if full_name else ""
    )
    text = " ".join([name, description, " ".join(topics), full_name]).lower()
    tokens = set(tokenize(text))
    stack_text = " ".join([description, " ".join(topics)])
    pushed_raw = str(item.get("pushed_at") or "")
    licence = normalize_licence(item)
    return {
        "full_name": full_name,
        "repo_url": url,
        "name": name,
        "description": description,
        "stars": int(item.get("stargazers_count") or 0),
        "licence": licence,
        "licence_status": licence_status(licence),
        "pushed_at": pushed_raw[:10],
        "topics": topics,
        "archived": bool(item.get("archived", False)),
        "fork": bool(item.get("fork", False)),
        "sources": [source_id],
        "opencode_mentioned": "opencode" in tokens,
        "skill_terms": bool(tokens & {"skill", "skills"}),
        "stack_specific": detect_stack(stack_text),
        "in_registry": False,
        "flags": [],
        "score": 0,
        "reasons": [],
        "skill_md_status": "unverified",
        "skill_md_paths": [],
        "script_files": [],
        "_default_branch": str(item.get("default_branch") or "main"),
    }


def dedupe_items(items: list[dict]) -> tuple[list[dict], int, int]:
    by_url: dict[str, dict] = {}
    skipped_fork = 0
    skipped_archived = 0
    order: list[str] = []
    for item in items:
        url = item["repo_url"] or item["full_name"].lower()
        if item["fork"]:
            skipped_fork += 1
            continue
        if item["archived"]:
            skipped_archived += 1
            continue
        existing = by_url.get(url)
        if existing is None:
            by_url[url] = item
            order.append(url)
        else:
            existing["sources"] = sorted(set(existing["sources"]) | set(item["sources"]))
    return [by_url[key] for key in order], skipped_fork, skipped_archived


# --------------------------------------------------------------------------- scoring

def registry_repo_map(registry: dict) -> dict[str, str]:
    mapping = {}
    for entry in registry.get("entries", []):
        url = normalize_repo_url(entry.get("repo"))
        if url:
            mapping[url] = entry["id"]
    return mapping


def entry_id_tokens(entry: dict) -> set[str]:
    return {
        tok for tok in tokenize(str(entry.get("id") or ""))
        if len(tok) >= 4 and tok not in STOPWORDS
    }


def entry_skill_names(entry: dict) -> set[str]:
    names = set()
    for skill in entry.get("adopted_skills") or []:
        norm = normalize_name(str(skill))
        if norm:
            names.add(norm)
    return names


def overlap_hits(candidate: dict, registry: dict, skip_id: str | None) -> list[str]:
    # Description is excluded: generic words there ("security", "audit") are
    # not identity evidence for registry overlap.
    name_tokens = tokenize(" ".join([
        candidate["name"], candidate["full_name"], " ".join(candidate["topics"]),
    ]))
    cand_tokens = set(name_tokens)
    cand_normalized = {normalize_name(candidate["name"]), normalize_name(candidate["full_name"])}
    cand_joined = f" {' '.join(name_tokens)} "
    hits = []
    for entry in registry.get("entries", []):
        eid = entry["id"]
        if eid == skip_id:
            continue
        by_token = bool(entry_id_tokens(entry) & cand_tokens)
        by_skill = any(
            skill in cand_normalized or f" {skill} " in cand_joined
            for skill in entry_skill_names(entry)
        )
        if by_token or by_skill:
            hits.append(eid)
    return hits


def enrich_status(state: dict | None) -> str:
    if not state or state.get("error") or not state.get("checked"):
        return "unverified"
    if state.get("skill_md_paths"):
        return "verified"
    if state.get("truncated"):
        return "unverified"
    return "none"


def score_candidate(
    candidate: dict,
    today: date,
    since_days: int,
    registry: dict,
    enrich: dict | None,
    skip_overlap_id: str | None = None,
) -> None:
    flags: list[str] = []
    reasons: list[str] = []

    if enrich is not None:
        candidate["skill_md_paths"] = list(enrich.get("skill_md_paths") or [])
        candidate["script_files"] = list(enrich.get("script_files") or [])
        candidate["skill_md_status"] = enrich_status(enrich)
        if enrich.get("truncated"):
            flags.append("tree-truncated")

    if candidate["skill_md_status"] == "verified":
        score = 0

        def add(delta: int, reason: str) -> None:
            nonlocal score
            score += delta
            reasons.append(reason)

        add(35, "SKILL.md +35")

        stars = candidate["stars"]
        if stars >= 1000:
            add(20, f"{stars} stars +20")
        elif stars >= 250:
            add(12, f"{stars} stars +12")
        elif stars >= 75:
            add(6, f"{stars} stars +6")

        pushed = None
        if candidate["pushed_at"]:
            try:
                pushed = date.fromisoformat(candidate["pushed_at"])
            except ValueError:
                pushed = None
        if pushed is not None:
            age = max((today - pushed).days, 0)
            if age <= 30:
                add(10, f"pushed {age}d +10")
            elif age <= 90:
                add(5, f"pushed {age}d +5")

        if len(candidate["skill_md_paths"]) >= 2 or len(candidate["script_files"]) >= 1:
            add(10, "multi-skill pack +10")
    else:
        score = 0

    for eid in overlap_hits(candidate, registry, skip_overlap_id):
        flags.append(f"overlap:{eid}")

    candidate["score"] = score
    candidate["reasons"] = reasons
    candidate["flags"] = sorted(set(flags))


def sort_key(candidate: dict):
    return (-candidate["score"], -candidate["stars"], candidate["full_name"].lower())


# --------------------------------------------------------------------------- fixtures

def read_fixture(fixtures: Path, name: str, default):
    path = fixtures / f"{name}.json"
    if not path.is_file():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise RadarError(f"invalid fixture {path}: {exc}") from exc


def fixture_key(prefix: str, full_name: str) -> str:
    owner, _, repo = full_name.partition("/")
    return f"{prefix}_{owner}__{repo}"


# --------------------------------------------------------------------------- scan stages

@dataclass
class ScanResult:
    payload: dict
    exit_code: int
    registry: dict
    warnings: list[str] = field(default_factory=list)


def is_meaningful_sha(value: object) -> bool:
    return isinstance(value, str) and bool(SHA40_RE.match(value.strip().lower()))


def enrich_tree(tree: dict) -> tuple[list[str], list[str], bool]:
    skill_paths: list[str] = []
    script_files: list[str] = []
    entries = tree.get("tree") if isinstance(tree, dict) else None
    for entry in entries or []:
        if not isinstance(entry, dict) or entry.get("type") not in (None, "blob"):
            continue
        path = str(entry.get("path") or "")
        if not path:
            continue
        base = path.rsplit("/", 1)[-1]
        if base.lower() == "skill.md":
            skill_paths.append(path)
            continue
        lower = base.lower()
        if lower.endswith(SCRIPT_SUFFIXES) or lower == "package.json" or lower.startswith("install"):
            script_files.append(path)
    return sorted(skill_paths)[:10], sorted(script_files)[:15], bool(tree.get("truncated")) if isinstance(tree, dict) else False


def scan(
    registry: dict,
    queries: list[dict],
    today: date,
    since_days: int,
    limit: int,
    watch: bool,
    fetch: Fetch | None,
    fixtures: Path | None,
) -> ScanResult:
    fetch = fetch or default_fetch
    headers = github_headers()
    warnings: list[str] = []
    rate_limited = False
    hard_errors = 0
    raw_items: list[dict] = []

    def fixture_or_fetch(name: str, url: str, default):
        if fixtures is not None:
            return read_fixture(fixtures, name, default)
        return fetch_json(fetch, url, headers)

    for query in queries:
        qid = query["id"]
        try:
            if fixtures is not None:
                data = read_fixture(fixtures, f"search_{qid}", {"items": []})
            else:
                data = fetch_json(fetch, search_url(query["query"], query["sort"]), headers)
        except RateLimitError as exc:
            warnings.append(f"rate limit during search ({qid}); stopped; reset at {exc.reset}")
            rate_limited = True
            break
        except FetchError as exc:
            warnings.append(f"source {qid}: {exc}")
            hard_errors += 1
            continue
        items = data.get("items") if isinstance(data, dict) else None
        if not isinstance(items, list):
            warnings.append(f"source {qid}: unexpected response shape")
            hard_errors += 1
            continue
        for item in items:
            if isinstance(item, dict) and item.get("full_name"):
                raw_items.append(normalize_item(item, qid, today))

    repo_map = registry_repo_map(registry)
    deduped, skipped_fork, skipped_archived = dedupe_items(raw_items)
    candidates: list[dict] = []
    in_registry: list[dict] = []
    for cand in deduped:
        registry_id = repo_map.get(cand["repo_url"])
        cand["in_registry"] = registry_id is not None
        if registry_id is not None:
            in_registry.append(cand)
        else:
            candidates.append(cand)

    # Enrich every non-registry candidate (sequential) so ranking does not
    # depend on a preliminary score computed before the SKILL.md gate.
    enrich_states: dict[str, dict] = {}
    if not rate_limited:
        for cand in candidates:
            url_key = cand["repo_url"]
            branch = cand.get("_default_branch") or "main"
            tree_url = f"{API}/repos/{cand['full_name']}/git/trees/{urllib.parse.quote(branch, safe='')}?recursive=1"
            try:
                tree = fixture_or_fetch(fixture_key("tree", cand["full_name"]), tree_url, {"tree": []})
            except RateLimitError as exc:
                warnings.append(f"rate limit during enrich ({cand['full_name']}); stopped; reset at {exc.reset}")
                rate_limited = True
                break
            except FetchError as exc:
                warnings.append(f"enrich {cand['full_name']}: {exc}")
                enrich_states[url_key] = {"checked": False, "error": True}
                continue
            if not isinstance(tree, dict) or not isinstance(tree.get("tree"), list):
                warnings.append(f"enrich {cand['full_name']}: unexpected response shape")
                enrich_states[url_key] = {"checked": False, "error": True}
                continue
            skill_paths, script_files, truncated = enrich_tree(tree)
            if truncated:
                warnings.append(f"enrich {cand['full_name']}: tree truncated")
            enrich_states[url_key] = {
                "checked": True, "error": False, "truncated": truncated,
                "skill_md_paths": skill_paths, "script_files": script_files,
            }

    for cand in candidates:
        score_candidate(cand, today, since_days, registry, enrich_states.get(cand["repo_url"]))
    for cand in in_registry:
        score_candidate(
            cand, today, since_days, registry, None,
            skip_overlap_id=repo_map.get(cand["repo_url"]),
        )

    ranked: list[dict] = []
    skipped_skill_none = 0
    skipped_skill_unverified = 0
    for cand in candidates:
        status = cand["skill_md_status"]
        if status == "verified":
            ranked.append(cand)
        elif status == "none":
            skipped_skill_none += 1
            warnings.append(f"skip {cand['full_name']}: no SKILL.md")
        else:
            skipped_skill_unverified += 1
            warnings.append(f"skip {cand['full_name']}: SKILL.md unverified")
    candidates = ranked

    # Drop internal keys before emitting.
    for cand in candidates:
        cand.pop("_default_branch", None)
    for cand in in_registry:
        cand.pop("_default_branch", None)

    candidates.sort(key=sort_key)
    candidates = candidates[:limit]

    watch_items: list[dict] = []
    if watch and not rate_limited:
        for entry in registry.get("entries", []):
            repo = entry.get("repo")
            sha = entry.get("evaluated_sha")
            parsed = parse_github_repo(repo)
            if not parsed or not sha:
                continue
            owner, name = parsed
            commits_url = f"{API}/repos/{owner}/{name}/commits?per_page=1"
            head_sha = None
            update_available = None
            try:
                data = fixture_or_fetch(
                    fixture_key("commits", f"{owner}/{name}"), commits_url, []
                )
            except RateLimitError as exc:
                warnings.append(f"rate limit during watch ({entry['id']}); stopped; reset at {exc.reset}")
                rate_limited = True
                break
            except FetchError as exc:
                warnings.append(f"watch {entry['id']}: {exc}")
                data = None
            if isinstance(data, list) and data and isinstance(data[0], dict):
                candidate_sha = data[0].get("sha")
                if is_meaningful_sha(candidate_sha):
                    head_sha = candidate_sha.strip().lower()
                    update_available = head_sha[:40] != str(sha).strip().lower()[:40]
            watch_items.append({
                "id": entry["id"],
                "status": entry.get("status", ""),
                "repo": entry.get("repo", ""),
                "evaluated_sha": sha,
                "head_sha": head_sha,
                "update_available": update_available,
            })

    if rate_limited:
        exit_code = 3
    elif not candidates and hard_errors > 0:
        exit_code = 4
    else:
        exit_code = 0

    payload = {
        "scoring_version": 2,
        "generated": today.isoformat(),
        "queries": [{"id": q["id"], "query": q["query"], "sort": q["sort"]} for q in queries],
        "warnings": warnings,
        "candidates": candidates,
        "in_registry": in_registry,
        "watch": watch_items,
        "skipped": {
            "fork": skipped_fork,
            "archived": skipped_archived,
            "skill_md_none": skipped_skill_none,
            "skill_md_unverified": skipped_skill_unverified,
        },
    }
    return ScanResult(payload=payload, exit_code=exit_code, registry=registry, warnings=warnings)


def parse_github_repo(url: str | None) -> tuple[str, str] | None:
    if not url:
        return None
    parsed = urllib.parse.urlparse(str(url).strip())
    if parsed.netloc.lower() not in ("github.com", "www.github.com"):
        return None
    parts = [p for p in parsed.path.strip("/").split("/") if p]
    if len(parts) < 2:
        return None
    owner = parts[0]
    repo = parts[1][:-4] if parts[1].lower().endswith(".git") else parts[1]
    if not re.match(r"^[A-Za-z0-9_.-]+$", owner) or not re.match(r"^[A-Za-z0-9_.-]+$", repo):
        return None
    return owner, repo


# --------------------------------------------------------------------------- markdown

def _cell(value: object) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def render_markdown(payload: dict, registry: dict, options: dict) -> str:
    today = payload["generated"]
    lines = [
        f"<!-- generated by frameworks/radar.py on {today}; re-run, do not hand-edit -->",
        "",
        "# Skill radar",
        "",
        f"Generated: {today}",
        "",
        f"Thresholds: since {options['since_days']}d (>= {options['since']}), "
        f"min stars {options['min_stars']}, limit {options['limit']}, "
        f"enrich {options['enrich']}, sources {options['sources']}, "
        f"watch {'on' if options['watch'] else 'off'}",
        "",
        "Scoring: scoring_version 2; gates: verified SKILL.md, licence "
        "pass/review/blocked, registry separated; signals max 75",
        "",
        f"Skipped: {payload['skipped']['fork']} fork, "
        f"{payload['skipped']['archived']} archived, "
        f"{payload['skipped']['skill_md_none']} no SKILL.md, "
        f"{payload['skipped']['skill_md_unverified']} unverified SKILL.md",
        "",
        "## Warnings",
        "",
    ]
    if payload["warnings"]:
        lines.extend(f"- {_cell(w)}" for w in payload["warnings"])
    else:
        lines.append("- (none)")
    lines += [
        "",
        "## Candidates",
        "",
        "| rank | repo | score | stars | licence | pushed | flags | reasons |",
        "|-----:|------|------:|------:|---------|--------|-------|---------|",
    ]
    if payload["candidates"]:
        for rank, cand in enumerate(payload["candidates"], start=1):
            flags = ", ".join(cand["flags"]) or "-"
            reasons = "; ".join(cand["reasons"]) or "-"
            repo = f"[{cand['full_name']}]({cand['repo_url']})" if cand["repo_url"] else cand["full_name"]
            lines.append(
                f"| {rank} | {_cell(repo)} | {cand['score']} | {cand['stars']} | "
                f"{_cell(cand['licence'])} | {_cell(cand['pushed_at'] or '-')} | "
                f"{_cell(flags)} | {_cell(reasons)} |"
            )
    else:
        lines.append("| - | (none) | - | - | - | - | - | - |")

    watch_by_id = {item["id"]: item for item in payload["watch"]}
    lines += [
        "",
        "## In registry",
        "",
        "| id | status | repo | evaluated_sha | head | update available |",
        "|----|--------|------|---------------|------|------------------|",
    ]
    for entry in registry.get("entries", []):
        eid = entry["id"]
        item = watch_by_id.get(eid)
        evaluated = str(entry.get("evaluated_sha") or "")
        evaluated_short = evaluated[:12] if evaluated else "-"
        if item is None:
            head = "-"
            update = "not checked"
        else:
            head = (item["head_sha"] or "")[:12] or "-"
            if item["update_available"] is True:
                update = "yes"
            elif item["update_available"] is False:
                update = "no"
            else:
                update = "unknown"
        lines.append(
            f"| {_cell(eid)} | {_cell(entry.get('status', ''))} | {_cell(entry.get('repo') or '-')} | "
            f"{_cell(evaluated_short)} | {_cell(head)} | {_cell(update)} |"
        )

    lines += [
        "",
        "## How to adopt",
        "",
        "Candidates are not registry entries until an operator evaluates and adopts them.",
        "See `docs/SKILL_RADAR.md` for the radar procedure, `docs/SCORECARD.md` for evaluation",
        "records, and `frameworks/registry.json` for the registry fields (`id`, `status`,",
        "`licence`, `repo`, `evaluated_sha`, `evaluated_date`, `adopted_skills`, `skill_root`, `notes`).",
        "Use `frameworks/adopt.py` to pull an adopted skill and `frameworks/scorecard.py` to record",
        "the evaluation.",
        "",
        "## Scoring",
        "",
        "Scoring version 2 (`scoring_version: 2` in JSON). Gates (no points):",
        "",
        "- SKILL.md verified: only `skill_md_status == \"verified\"` candidates are listed;",
        "  `none`/`unverified` are excluded and counted under `skipped`.",
        "- licence (`licence_status`): `pass` for MIT/Apache-2.0/BSD-2-Clause/BSD-3-Clause/",
        "  ISC/0BSD/CC-BY-4.0/CC0-1.0/Unlicense, `review` for weak copyleft (MPL-2.0, LGPL-*,",
        "  CC-BY-SA-*), `blocked` for everything else including GPL/AGPL/unknown/missing.",
        "- registry: exact repo matches stay in `in_registry`; token/adopted-skill overlap",
        "  adds `overlap:<id>` flag only (no points, no exclusion).",
        "",
        "Signals (verified candidates only, max 75):",
        "",
        "- verified `SKILL.md` +35 (`SKILL.md +35`).",
        "- stars: >=1000 +20, >=250 +12, >=75 +6.",
        "- freshness: pushed <=30d +10, <=90d +5, older 0 (GitHub pushed date, not a",
        "  meaningful-commit check; missing pushed_at 0).",
        "- multi-skill pack: >=2 `SKILL.md` paths or >=1 script file +10.",
        "- not scored: opencode mention, skill terms, topics, stack, registry overlap.",
        "- sort: `(-score, -stars, full_name.lower())`; `--limit` applies after sort.",
        "",
        "## Cadence",
        "",
        "Weekly refresh (run from the repository root):",
        "",
        "```bat",
        "python frameworks/radar.py scan --write",
        "```",
        "",
        "Optional scheduled workflow (v0.1 - not yet enabled):",
        "",
        "```yaml",
        "# v0.1 - not yet enabled",
        "on:",
        "  schedule:",
        "    - cron: '0 6 * * 1'",
        "jobs:",
        "  radar:",
        "    runs-on: ubuntu-latest",
        "    steps:",
        "      - uses: actions/checkout@v4",
        "      - run: python frameworks/radar.py scan --write",
        "      - run: git diff --exit-code docs/RADAR.md",
        "```",
        "",
    ]
    return "\n".join(lines)


# --------------------------------------------------------------------------- io / cli

def load_registry(path: Path) -> dict:
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise RadarError(f"cannot read registry {path}: {exc}") from exc
    try:
        registry = json.loads(raw)
    except ValueError as exc:
        raise RadarError(f"invalid JSON in registry {path}: {exc}") from exc
    if not isinstance(registry, dict) or not isinstance(registry.get("entries"), list):
        raise RadarError(f"registry {path} must be an object with an 'entries' list")
    for index, entry in enumerate(registry["entries"]):
        if not isinstance(entry, dict) or not isinstance(entry.get("id"), str) or not entry["id"].strip():
            raise RadarError(f"registry entry #{index} must be an object with a non-blank 'id'")
    return registry


def write_atomic(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(content.encode("utf-8"))
        os.replace(tmp_name, path)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def _iso_date(value: str) -> str:
    try:
        parsed = datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"must be YYYY-MM-DD: {value!r}") from exc
    if parsed.isoformat() != value:
        raise argparse.ArgumentTypeError(f"must be YYYY-MM-DD: {value!r}")
    return value


def _positive_int(value: str) -> int:
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"must be an integer: {value!r}") from exc
    if number < 1:
        raise argparse.ArgumentTypeError(f"must be >= 1: {value!r}")
    return number


def _non_negative_int(value: str) -> int:
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"must be an integer: {value!r}") from exc
    if number < 0:
        raise argparse.ArgumentTypeError(f"must be >= 0: {value!r}")
    return number


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="radar.py",
        description="Skill radar v2: find and score agent-skills repos on GitHub (read-only).",
    )
    parser.add_argument("command", nargs="?", default="scan", choices=("scan",),
                        help="command to run (default: scan)")
    parser.add_argument("--write", action="store_true",
                        help="write the report to --out (default: print to stdout, write nothing)")
    parser.add_argument("--out", default=None,
                        help="report path (.md or .json; default docs/RADAR.md)")
    parser.add_argument("--registry", type=Path, default=DEFAULT_REGISTRY,
                        help="registry JSON path (default frameworks/registry.json)")
    parser.add_argument("--since-days", type=_positive_int, default=180,
                        help="activity window in days (default: 180)")
    parser.add_argument("--min-stars", type=_non_negative_int, default=15,
                        help="minimum GitHub stars (default: 15)")
    parser.add_argument("--limit", type=_positive_int, default=25,
                        help="max candidates in report (default: 25)")
    parser.add_argument("--sources", default="all",
                        help="all or comma list of q1,q2,q3,q4 (default: all)")
    parser.add_argument("--no-watch", action="store_true",
                        help="skip commits check for registry entries")
    parser.add_argument("--fixtures", type=Path, default=None,
                        help="directory of fixture JSON files (offline; no network)")
    parser.add_argument("--today", type=_iso_date, default=None,
                        help="pin today's date YYYY-MM-DD (default: today UTC)")
    parser.add_argument("--json", action="store_true",
                        help="print the normalized JSON payload instead of markdown")
    return parser


def main(argv: list[str] | None = None, fetch: Fetch | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    today = date.fromisoformat(args.today) if args.today else datetime.now(timezone.utc).date()
    out_path = Path(args.out) if args.out else (
        DEFAULT_OUT.with_suffix(".json") if args.json else DEFAULT_OUT
    )
    if args.write:
        if out_path.suffix.lower() not in (".md", ".json"):
            print(f"error: --out must end in .md or .json: {out_path}", file=sys.stderr)
            return 1
        if args.json and out_path.suffix.lower() != ".json":
            print(f"error: --json with --write requires a .json --out: {out_path}", file=sys.stderr)
            return 1
        if not args.json and out_path.suffix.lower() != ".md":
            print(f"error: markdown report requires a .md --out: {out_path}", file=sys.stderr)
            return 1

    try:
        registry = load_registry(Path(args.registry))
        all_queries = build_queries(args.min_stars, (today - timedelta(days=args.since_days)).isoformat())
        queries = select_queries(all_queries, args.sources)
        if args.fixtures is not None and not Path(args.fixtures).is_dir():
            raise RadarError(f"fixtures directory not found: {args.fixtures}")
        result = scan(
            registry=registry,
            queries=queries,
            today=today,
            since_days=args.since_days,
            limit=args.limit,
            watch=not args.no_watch,
            fetch=fetch,
            fixtures=Path(args.fixtures) if args.fixtures is not None else None,
        )
    except RadarError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    payload = result.payload
    if args.json:
        content = json.dumps(payload, indent=2, sort_keys=False) + "\n"
        out_path_json = out_path
        if args.write:
            try:
                write_atomic(out_path_json, content)
            except OSError as exc:
                print(f"error: cannot write {out_path_json}: {exc}", file=sys.stderr)
                return 1
            print(f"Wrote {out_path_json} ({len(content.encode('utf-8'))} bytes, exit {result.exit_code})")
        else:
            sys.stdout.write(content)
    else:
        options = {
            "since_days": args.since_days,
            "since": (today - timedelta(days=args.since_days)).isoformat(),
            "min_stars": args.min_stars,
            "limit": args.limit,
            "enrich": "all",
            "sources": args.sources,
            "watch": not args.no_watch,
        }
        content = render_markdown(payload, registry, options)
        if args.write:
            try:
                write_atomic(out_path, content)
            except OSError as exc:
                print(f"error: cannot write {out_path}: {exc}", file=sys.stderr)
                return 1
            print(f"Wrote {out_path} ({len(content.encode('utf-8'))} bytes, exit {result.exit_code})")
        else:
            sys.stdout.write(content)
    return result.exit_code


if __name__ == "__main__":
    sys.exit(main())
