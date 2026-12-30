"""Transform radar JSON, registry, usage and history snapshots into the public site dataset."""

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

SCHEMA_VERSION = 1
DEFAULT_THRESHOLDS = {
    "min_stars": 50,
    "since_days": 90,
    "limit": 25,
    "enrich": 5,
    "sources": "all",
    "watch": True,
}

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_SNAPSHOT_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})\.json$")

CANDIDATE_KEYS = (
    "rank", "full_name", "repo_url", "name", "description", "score", "stars", "licence",
    "pushed_at", "topics", "flags", "reasons", "opencode_mentioned", "skill_terms",
    "stack_specific", "skill_md_paths", "script_files",
)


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
    return payload


def map_candidate(raw: object) -> dict | None:
    if not isinstance(raw, dict):
        return None
    full_name = raw.get("full_name")
    if not isinstance(full_name, str) or not full_name.strip():
        return None
    licence = raw.get("licence")
    return {
        "rank": 0,
        "full_name": full_name,
        "repo_url": _string(raw.get("repo_url")),
        "name": _string(raw.get("name")),
        "description": _string(raw.get("description")),
        "score": _int_or_zero(raw.get("score")),
        "stars": _int_or_zero(raw.get("stars")),
        "licence": licence if isinstance(licence, str) and licence.strip() else "unknown",
        "pushed_at": _string(raw.get("pushed_at")),
        "topics": _list(raw.get("topics")),
        "flags": _list(raw.get("flags")),
        "reasons": _list(raw.get("reasons")),
        "opencode_mentioned": bool(raw.get("opencode_mentioned")),
        "skill_terms": bool(raw.get("skill_terms")),
        "stack_specific": bool(raw.get("stack_specific")),
        "skill_md_paths": _list(raw.get("skill_md_paths")),
        "script_files": _list(raw.get("script_files")),
    }


def build_adopted(registry: dict, watch: list[dict]) -> list[dict]:
    entries = registry.get("entries") if isinstance(registry, dict) else None
    if not isinstance(entries, list):
        raise BuildError("registry must be an object with an 'entries' list")
    watched: dict[str, dict] = {}
    for item in watch:
        if isinstance(item, dict) and isinstance(item.get("id"), str):
            watched[item["id"]] = item
    adopted = []
    for entry in entries:
        if not isinstance(entry, dict) or entry.get("status") != "active":
            continue
        pack_id = entry.get("id")
        match = watched.get(pack_id) if isinstance(pack_id, str) else None
        head = _string(match.get("head_sha")) if match else ""
        update = match.get("update_available") if match else None
        adopted.append({
            "id": pack_id,
            "status": entry.get("status"),
            "repo": _string(entry.get("repo")),
            "evaluated_sha": _string(entry.get("evaluated_sha")),
            "head": head or None,
            "update_available": update if isinstance(update, bool) else None,
        })
    return adopted


def _usage_problem(usage: object) -> str | None:
    if not isinstance(usage, dict):
        return "usage must be a JSON object"
    packs = usage.get("packs")
    if not isinstance(packs, dict):
        return "usage 'packs' must be an object"
    for pack_id, pack in packs.items():
        if not isinstance(pack, dict):
            return f"usage pack {pack_id!r} must be an object"
        if "clean_runs" not in pack:
            continue
        runs = pack["clean_runs"]
        if not isinstance(runs, dict):
            return f"usage pack {pack_id!r} clean_runs must be an object"
        for week, count in runs.items():
            if not isinstance(week, str) or not week or not _is_int(count) or count < 0:
                return f"usage pack {pack_id!r} has an invalid clean_runs entry"
    return None


def _stored_star_points(snapshot: dict, pack_id: str) -> list[dict]:
    trends = snapshot.get("trends")
    pack = trends.get(pack_id) if isinstance(trends, dict) else None
    stars = pack.get("stars") if isinstance(pack, dict) else None
    points = stars.get("points") if isinstance(stars, dict) else None
    if not isinstance(points, list):
        return []
    return [p for p in points
            if isinstance(p, dict) and _valid_date(p.get("label")) and _is_int(p.get("value"))]


def _series(points: list[dict]) -> dict:
    return {
        "points": points,
        "count": len(points),
        "state": "ready" if len(points) >= 2 else "collecting",
        "current": points[-1]["value"] if points else None,
    }


def build_trends(adopted: list[dict], snapshots: list[dict], usage: dict | None,
                 warnings: list[str], stars: dict | None = None,
                 generated: str | None = None) -> dict:
    if usage is not None:
        problem = _usage_problem(usage)
        if problem:
            warnings.append(f"usage.json ignored: {problem}")
            usage = None
    # Same-date snapshots overlay in input order, so the current site (passed last) wins.
    ordered = sorted(
        (s for s in snapshots if isinstance(s, dict) and _valid_date(s.get("generated"))),
        key=lambda s: s["generated"],
    )
    packs = usage.get("packs") if usage else {}

    trends = {}
    for pack in adopted:
        pack_id = pack["id"]
        wanted = radar.normalize_repo_url(pack["repo"])
        by_date: dict[str, int] = {}
        for snapshot in ordered:
            own = None
            entries = _list(snapshot.get("in_registry")) + _list(snapshot.get("candidates"))
            for entry in entries:
                if not isinstance(entry, dict):
                    continue
                if not wanted or radar.normalize_repo_url(entry.get("repo_url")) != wanted:
                    continue
                entry_stars = entry.get("stars")
                own = entry_stars if _is_int(entry_stars) else None
                break
            if isinstance(stars, dict) and generated is not None and snapshot["generated"] == generated:
                fetched = stars.get(pack_id)
                if _is_int(fetched) and fetched >= 0:
                    own = fetched
            # A full site snapshot carries its earlier points in 'trends'; keep them, then
            # overlay the point computed from the snapshot's own registry/candidate rows.
            stored = _stored_star_points(snapshot, pack_id)
            if own is None and not stored:
                continue
            for point in stored:
                by_date[point["label"]] = point["value"]
            if own is not None:
                by_date[snapshot["generated"]] = own
        star_points = [{"label": day, "value": by_date[day]} for day in sorted(by_date)]

        pack_usage = packs.get(pack_id) if packs else None
        runs = pack_usage.get("clean_runs") if isinstance(pack_usage, dict) else None
        clean_points = []
        if isinstance(runs, dict):
            for week in sorted(runs):
                count = runs[week]
                if isinstance(week, str) and _is_int(count) and count >= 0:
                    clean_points.append({"label": week, "value": count})

        trends[pack_id] = {"stars": _series(star_points), "clean_runs": _series(clean_points)}
    return trends


def _snapshot_problem(snapshot: object, stem: str) -> str | None:
    if not isinstance(snapshot, dict):
        return "snapshot must be a JSON object"
    if snapshot.get("generated") != stem:
        return "snapshot 'generated' does not match file name"
    if not isinstance(snapshot.get("in_registry"), list) or not isinstance(snapshot.get("candidates"), list):
        return "snapshot must contain 'in_registry' and 'candidates' lists"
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


def build_site_data(payload: dict, registry: dict, thresholds: dict | None = None,
                    usage: dict | None = None, history: list[dict] | None = None,
                    stars: dict | None = None) -> dict:
    payload = validate_payload(payload)
    if thresholds is None:
        thresholds = dict(DEFAULT_THRESHOLDS)
    elif not isinstance(thresholds, dict):
        raise BuildError("thresholds must be an object")

    warnings = list(payload["warnings"])
    candidates = _ranked(payload["candidates"])
    in_registry = _ranked(payload["in_registry"])
    adopted = build_adopted(registry, payload["watch"])

    current = {"generated": payload["generated"], "in_registry": in_registry, "candidates": candidates}
    snapshots = list(history or []) + [current]
    trends = build_trends(adopted, snapshots, usage, warnings, stars=stars,
                          generated=payload["generated"])

    return {
        "schema_version": SCHEMA_VERSION,
        "generated": payload["generated"],
        "thresholds": thresholds,
        "sources": payload["queries"],
        "skipped": payload["skipped"],
        "warnings": warnings,
        "candidates": candidates,
        "adopted": adopted,
        "in_registry": in_registry,
        "trends": trends,
    }


def _ranked(raw_items: list) -> list[dict]:
    mapped = [item for item in (map_candidate(raw) for raw in raw_items) if item is not None]
    for rank, item in enumerate(mapped, 1):
        item["rank"] = rank
    return mapped


def write_outputs(site: dict, out_path: Path, history_dir: Path) -> None:
    content = json.dumps(site, indent=2, ensure_ascii=False) + "\n"
    radar.write_atomic(Path(out_path), content)
    radar.write_atomic(Path(history_dir) / f"{site['generated']}.json", content)


def _stars_problem(data: object) -> str | None:
    if not isinstance(data, dict):
        return "stars file must be a JSON object"
    stars = data.get("stars")
    if not isinstance(stars, dict):
        return "stars 'stars' must be an object"
    for pack_id, count in stars.items():
        if not isinstance(pack_id, str) or not pack_id or not _is_int(count) or count < 0:
            return "stars must map pack ids to non-negative integers"
    return None


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Build the public Skills Radar site dataset.")
    parser.add_argument("--radar", required=True, type=Path, help="radar --json output payload")
    parser.add_argument("--registry", default=Path("tools/registry.json"), type=Path)
    parser.add_argument("--out", default=Path("docs/data/radar.json"), type=Path)
    parser.add_argument("--history-dir", default=Path("docs/data/history"), type=Path)
    parser.add_argument("--usage", default=Path("docs/data/usage.json"), type=Path)
    parser.add_argument("--stars", default=None, type=Path, help="fetch_stars.py output JSON")
    parser.add_argument("--min-stars", type=int, default=DEFAULT_THRESHOLDS["min_stars"])
    parser.add_argument("--since-days", type=int, default=DEFAULT_THRESHOLDS["since_days"])
    parser.add_argument("--limit", type=int, default=DEFAULT_THRESHOLDS["limit"])
    parser.add_argument("--enrich", type=int, default=DEFAULT_THRESHOLDS["enrich"])
    parser.add_argument("--sources", default=DEFAULT_THRESHOLDS["sources"])
    parser.add_argument("--no-watch", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        payload = validate_payload(load_json(args.radar))
        registry = load_json(args.registry)
        if not isinstance(registry, dict) or not isinstance(registry.get("entries"), list):
            raise BuildError("registry must be an object with an 'entries' list")

        extra_warnings: list[str] = []
        usage = None
        if args.usage.exists():
            try:
                usage = load_json(args.usage)
            except BuildError as exc:
                extra_warnings.append(f"usage.json ignored: {exc}")

        stars = None
        if args.stars is not None and args.stars.exists():
            try:
                loaded_stars = load_json(args.stars)
            except BuildError as exc:
                extra_warnings.append(f"stars.json ignored: {exc}")
            else:
                problem = _stars_problem(loaded_stars)
                if problem:
                    extra_warnings.append(f"stars.json ignored: {problem}")
                else:
                    stars = loaded_stars["stars"]

        history = load_history(args.history_dir, extra_warnings)
        # Keep same-date history: the current site is appended last, so its own/stars values
        # override that date while stored points survive a partial stars fetch.

        thresholds = {
            "min_stars": args.min_stars,
            "since_days": args.since_days,
            "limit": args.limit,
            "enrich": args.enrich,
            "sources": args.sources,
            "watch": not args.no_watch,
        }
        site = build_site_data(payload, registry, thresholds, usage=usage, history=history,
                               stars=stars)
        site["warnings"].extend(extra_warnings)
        write_outputs(site, args.out, args.history_dir)
    except (BuildError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
