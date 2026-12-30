"""Fetch GitHub star counts for active registry packs."""

from __future__ import annotations

import argparse
import datetime
import json
import os
import sys
import urllib.request
from pathlib import Path

# Runnable as `python tools/fetch_stars.py` from the repo root.
_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from tools import radar

API_REPO = "https://api.github.com/repos/{owner}/{name}"
REPO_PREFIX = "https://github.com/"


def _parse_repo(repo: object) -> tuple[str, str] | None:
    if not isinstance(repo, str) or not repo.startswith(REPO_PREFIX):
        return None
    rest = repo[len(REPO_PREFIX):].strip("/")
    if "?" in rest or "#" in rest:
        return None
    parts = rest.split("/")
    if len(parts) != 2 or not all(parts) or any(p.isspace() for p in parts):
        return None
    return parts[0], parts[1]


def _urllib_fetch(url: str, headers: dict) -> dict:
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=20) as response:
        return json.loads(response.read().decode("utf-8"))


def _headers(token: str) -> dict:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "skillsradar-stars",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def _load_registry(path: Path) -> dict:
    try:
        registry = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"cannot load registry {path}: {exc}") from exc
    if not isinstance(registry, dict) or not isinstance(registry.get("entries"), list):
        raise ValueError("registry must be an object with an 'entries' list")
    return registry


def fetch_stars(registry: dict, fetch: object) -> dict[str, int]:
    headers = _headers(os.environ.get("GITHUB_TOKEN", ""))
    stars: dict[str, int] = {}
    for entry in registry["entries"]:
        if not isinstance(entry, dict) or entry.get("status") != "active":
            continue
        entry_id = entry.get("id")
        if not isinstance(entry_id, str) or not entry_id:
            print("warning: skipping registry entry without id", file=sys.stderr)
            continue
        parsed = _parse_repo(entry.get("repo"))
        if parsed is None:
            print(f"warning: {entry_id}: malformed repo {entry.get('repo')!r}", file=sys.stderr)
            continue
        owner, name = parsed
        try:
            data = fetch(API_REPO.format(owner=owner, name=name), dict(headers))
        except Exception as exc:
            print(f"warning: {entry_id}: fetch failed: {exc}", file=sys.stderr)
            continue
        count = data.get("stargazers_count") if isinstance(data, dict) else None
        if not (isinstance(count, int) and not isinstance(count, bool) and count >= 0):
            print(f"warning: {entry_id}: invalid stargazers_count {count!r}", file=sys.stderr)
            continue
        stars[entry_id] = count
    return stars


def main(argv: list[str] | None = None, fetch: object = None) -> int:
    parser = argparse.ArgumentParser(description="Fetch GitHub star counts for active registry packs.")
    parser.add_argument("--registry", default=Path("tools/registry.json"), type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        registry = _load_registry(args.registry)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    stars = fetch_stars(registry, fetch or _urllib_fetch)
    payload = {
        "generated": datetime.datetime.now(datetime.timezone.utc).date().isoformat(),
        "stars": stars,
    }
    try:
        radar.write_atomic(args.out, json.dumps(payload, indent=2, ensure_ascii=False) + "\n")
    except OSError as exc:
        print(f"error: cannot write {args.out}: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
