"""Transform radar JSON and history snapshots into the public site dataset."""

from __future__ import annotations

import argparse
import datetime
import json
import re
import sys
from pathlib import Path

# Runnable as `python tools/build_site_data.py` from the repo root.
_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from tools import radar

SCHEMA_VERSION = 2
DEFAULT_THRESHOLDS = {
    "min_stars": 15,
    "since_days": 180,
    "limit": 25,
    "enrich": "all",
    "sources": "all",
    "watch": True,
}

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_SNAPSHOT_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})\.json$")

CANDIDATE_KEYS = (
    "rank", "full_name", "repo_url", "name", "description", "score", "stars", "licence",
    "licence_status", "pushed_at", "topics", "flags", "reasons", "opencode_mentioned",
    "skill_terms", "stack_specific", "skill_md_paths", "script_files", "trend",
)

LICENCE_STATUSES = ("pass", "review", "blocked")


class BuildError(Exception):
    pass


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _valid_date(value: object) -> bool:
    if not isinstance(value, str) or not _DATE_RE.match(value):
        return False
    try:
        datetime.date.fromisoformat(value)
    except ValueError:
        return False
    return True


def _string(value: object, default: str = "") -> str:
    return value if isinstance(value, str) else default


def _list(value: object) -> list:
    return list(value) if isinstance(value, list) else []


def _int_or_zero(value: object) -> int:
    return value if _is_int(value) else 0


def load_json(path: Path) -> object:
    try:
        raw = Path(path).read_text(encoding="utf-8")
    except OSError as exc:
        raise BuildError(f"cannot read {path}: {exc}") from exc
    try:
        return json.loads(raw)
    except ValueError as exc:
        raise BuildError(f"invalid JSON in {path}: {exc}") from exc


def validate_payload(payload: object) -> dict:
    if not isinstance(payload, dict):
        raise BuildError("radar payload must be a JSON object")
    if not _valid_date(payload.get("generated")):
        raise BuildError("radar payload 'generated' must be a YYYY-MM-DD date")
    for key in ("candidates", "in_registry", "watch", "queries", "warnings"):
        if not isinstance(payload.get(key), list):
            raise BuildError(f"radar payload '{key}' must be a list")
    if not isinstance(payload.get("skipped"), dict):
        raise BuildError("radar payload 'skipped' must be an object")
    scoring_version = payload.get("scoring_version", 1)
    if not _is_int(scoring_version) or scoring_version < 1:
        raise BuildError("radar payload 'scoring_version' must be a positive integer")
    normalized = dict(payload)
    normalized["scoring_version"] = scoring_version
    return normalized


def map_candidate(raw: object) -> dict | None:
    if not isinstance(raw, dict):
        return None
    full_name = raw.get("full_name")
    if not isinstance(full_name, str) or not full_name.strip():
        return None
    licence = raw.get("licence")
    licence_status = raw.get("licence_status")
    return {
        "rank": 0,
        "full_name": full_name,
        "repo_url": _string(raw.get("repo_url")),
        "name": _string(raw.get("name")),
        "description": _string(raw.get("description")),
        "score": _int_or_zero(raw.get("score")),
        "stars": _int_or_zero(raw.get("stars")),
        "licence": licence if isinstance(licence, str) and licence.strip() else "unknown",
        "licence_status": licence_status if licence_status in LICENCE_STATUSES else "blocked",
        "pushed_at": _string(raw.get("pushed_at")),
        "topics": _list(raw.get("topics")),
        "flags": _list(raw.get("flags")),
        "reasons": _list(raw.get("reasons")),
        "opencode_mentioned": bool(raw.get("opencode_mentioned")),
        "skill_terms": bool(raw.get("skill_terms")),
        "stack_specific": bool(raw.get("stack_specific")),
        "skill_md_paths": _list(raw.get("skill_md_paths")),
        "script_files": _list(raw.get("script_files")),
        "trend": "flat",
    }


def _candidate_key(candidate: dict) -> tuple[str, str]:
    return (
        radar.normalize_repo_url(candidate.get("repo_url")),
        _string(candidate.get("full_name")).strip().lower(),
    )


def _previous_candidate(candidate: dict, by_url: dict, by_name: dict) -> dict | None:
    url_key, name_key = _candidate_key(candidate)
    if url_key and url_key in by_url:
        return by_url[url_key]
    if name_key and name_key in by_name:
        return by_name[name_key]
    return None


def _latest_snapshot(history: list[dict] | None, generated: str,
                     scoring_version: int = 1) -> dict | None:
    snapshots = [
        s for s in (history or [])
        if isinstance(s, dict) and _valid_date(s.get("generated"))
        and s.get("generated") < generated and isinstance(s.get("candidates"), list)
        and _is_int(s.get("scoring_version", 1))
        and s.get("scoring_version", 1) == scoring_version
    ]
    if not snapshots:
        return None
    return max(snapshots, key=lambda s: s["generated"])


def _sign(value: int) -> int:
    return (value > 0) - (value < 0)


def compute_trends(candidates: list[dict], history: list[dict] | None, generated: str,
                   scoring_version: int = 1) -> None:
    snapshot = _latest_snapshot(history, generated, scoring_version)
    if snapshot is None:
        for candidate in candidates:
            candidate["trend"] = "flat"
        return
    by_url: dict[str, dict] = {}
    by_name: dict[str, dict] = {}
    for raw in snapshot["candidates"]:
        if not isinstance(raw, dict):
            continue
        url_key, name_key = _candidate_key(raw)
        if url_key:
            by_url.setdefault(url_key, raw)
        if name_key:
            by_name.setdefault(name_key, raw)
    for candidate in candidates:
        prev = _previous_candidate(candidate, by_url, by_name)
        if prev is None:
            candidate["trend"] = "flat"
            continue
        votes: list[int] = []
        if _is_int(candidate.get("score")) and _is_int(prev.get("score")):
            votes.append(_sign(candidate["score"] - prev["score"]))
        if _is_int(candidate.get("rank")) and _is_int(prev.get("rank")):
            votes.append(_sign(prev["rank"] - candidate["rank"]))
        cur_stars, prev_stars = candidate.get("stars"), prev.get("stars")
        if _is_int(cur_stars) and _is_int(prev_stars) and cur_stars > 0 and prev_stars > 0:
            votes.append(_sign(cur_stars - prev_stars))
        total = sum(votes)
        candidate["trend"] = "up" if total > 0 else "down" if total < 0 else "flat"


def _snapshot_problem(snapshot: object, stem: str) -> str | None:
    if not isinstance(snapshot, dict):
        return "snapshot must be a JSON object"
    if snapshot.get("generated") != stem:
        return "snapshot 'generated' does not match file name"
    if not isinstance(snapshot.get("candidates"), list):
        return "snapshot must contain a 'candidates' list"
    if "scoring_version" in snapshot:
        version = snapshot.get("scoring_version")
        if not _is_int(version) or version < 1:
            return "snapshot 'scoring_version' must be a positive integer"
    return None


def load_history(history_dir: Path, warnings: list[str] | None = None) -> list[dict]:
    history_dir = Path(history_dir)
    if not history_dir.is_dir():
        return []
    snapshots = []
    for path in sorted(history_dir.iterdir()):
        match = _SNAPSHOT_RE.match(path.name)
        if not match or not path.is_file():
            continue
        try:
            snapshot = load_json(path)
        except BuildError as exc:
            if warnings is not None:
                warnings.append(f"history snapshot {path.name} skipped: {exc}")
            continue
        problem = _snapshot_problem(snapshot, match.group(1))
        if problem:
            if warnings is not None:
                warnings.append(f"history snapshot {path.name} skipped: {problem}")
            continue
        snapshots.append(snapshot)
    return snapshots


def build_site_data(payload: dict, thresholds: dict | None = None,
                    history: list[dict] | None = None) -> dict:
    payload = validate_payload(payload)
    if thresholds is None:
        thresholds = dict(DEFAULT_THRESHOLDS)
    elif not isinstance(thresholds, dict):
        raise BuildError("thresholds must be an object")

    scoring_version = payload["scoring_version"]
    warnings = list(payload["warnings"])
    candidates = _ranked(payload["candidates"])
    compute_trends(candidates, history, payload["generated"], scoring_version)

    return {
        "schema_version": SCHEMA_VERSION,
        "scoring_version": scoring_version,
        "generated": payload["generated"],
        "thresholds": thresholds,
        "sources": payload["queries"],
        "skipped": payload["skipped"],
        "warnings": warnings,
        "candidates": candidates,
    }


def _ranked(raw_items: list) -> list[dict]:
    mapped = [item for item in (map_candidate(raw) for raw in raw_items) if item is not None]
    for rank, item in enumerate(mapped, 1):
        item["rank"] = rank
    return mapped


def write_outputs(site: dict, out_path: Path, history_dir: Path) -> None:
    content = json.dumps(site, indent=2, ensure_ascii=False) + "\n"
    # history first: a failed history write must not publish live data missing its day
    radar.write_atomic(Path(history_dir) / f"{site['generated']}.json", content)
    radar.write_atomic(Path(out_path), content)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Build the public Skills Radar site dataset.")
    parser.add_argument("--radar", required=True, type=Path, help="radar --json output payload")
    parser.add_argument("--out", default=Path("docs/data/radar.json"), type=Path)
    parser.add_argument("--history-dir", default=Path("docs/data/history"), type=Path)
    parser.add_argument("--min-stars", type=int, default=DEFAULT_THRESHOLDS["min_stars"])
    parser.add_argument("--since-days", type=int, default=DEFAULT_THRESHOLDS["since_days"])
    parser.add_argument("--limit", type=int, default=DEFAULT_THRESHOLDS["limit"])
    parser.add_argument("--enrich", default=DEFAULT_THRESHOLDS["enrich"])
    parser.add_argument("--sources", default=DEFAULT_THRESHOLDS["sources"])
    parser.add_argument("--no-watch", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        payload = validate_payload(load_json(args.radar))
        extra_warnings: list[str] = []
        history = [s for s in load_history(args.history_dir, extra_warnings)
                   if s["generated"] != payload["generated"]]
        thresholds = {
            "min_stars": args.min_stars,
            "since_days": args.since_days,
            "limit": args.limit,
            "enrich": args.enrich,
            "sources": args.sources,
            "watch": not args.no_watch,
        }
        site = build_site_data(payload, thresholds, history=history)
        site["warnings"].extend(extra_warnings)
        write_outputs(site, args.out, args.history_dir)
    except (BuildError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
