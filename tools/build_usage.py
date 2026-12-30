"""Build sanitized clean-run aggregates from the private scorecard for public site usage."""

from __future__ import annotations

import argparse
import datetime
import json
import sys
from pathlib import Path

# Runnable as `python tools/build_usage.py` from the repo root.
_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from tools import radar

CLEAN_OUTCOME = "accepted"
OUTCOMES = ("accepted", "partial", "rejected")


class UsageError(Exception):
    pass


def is_clean_run(record: dict) -> bool:
    return (
        record.get("outcome") == CLEAN_OUTCOME
        and _is_count(record.get("ungrounded"))
        and record.get("ungrounded") == 0
        and _is_count(record.get("rework"))
        and record.get("rework") == 0
    )


def _is_count(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _canonical_date(value: object) -> bool:
    if not isinstance(value, str):
        return False
    try:
        parsed = datetime.date.fromisoformat(value)
    except ValueError:
        return False
    return parsed.isoformat() == value


def week_start(date_str: str) -> str:
    if not _canonical_date(date_str):
        raise UsageError(f"invalid date {date_str!r}: expected YYYY-MM-DD")
    parsed = datetime.date.fromisoformat(date_str)
    return (parsed - datetime.timedelta(days=parsed.weekday())).isoformat()


def _validate_record(record: object, where: str) -> dict:
    if not isinstance(record, dict):
        raise UsageError(f"{where}: record must be a JSON object")
    for key in ("id", "date", "target", "task"):
        if not isinstance(record.get(key), str):
            raise UsageError(f"{where}: field '{key}' must be a string")
    for key in ("id", "target", "task"):
        if not record[key].strip():
            raise UsageError(f"{where}: field '{key}' must not be blank")
    if not _canonical_date(record["date"]):
        raise UsageError(f"{where}: field 'date' must be YYYY-MM-DD: {record['date']!r}")
    for key in ("ungrounded", "rework", "iterations"):
        if not _is_count(record.get(key)):
            raise UsageError(f"{where}: field '{key}' must be an integer >= 0")
    if record.get("outcome") not in OUTCOMES:
        raise UsageError(f"{where}: field 'outcome' must be one of {', '.join(OUTCOMES)}")
    return record


def load_scorecard(path: Path) -> list[dict]:
    path = Path(path)
    if not path.exists():
        return []
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise UsageError(f"cannot read scorecard {path}: {exc}") from exc
    records: list[dict] = []
    for lineno, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except ValueError as exc:
            raise UsageError(f"{path}:{lineno}: invalid JSON: {exc}") from exc
        records.append(_validate_record(record, f"{path}:{lineno}"))
    return records


def load_registry(path: Path) -> dict:
    path = Path(path)
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise UsageError(f"cannot read registry {path}: {exc}") from exc
    try:
        registry = json.loads(raw)
    except ValueError as exc:
        raise UsageError(f"invalid JSON in registry {path}: {exc}") from exc
    if not isinstance(registry, dict) or not isinstance(registry.get("entries"), list):
        raise UsageError(f"registry {path} must be an object with an 'entries' list")
    return registry


def public_pack_ids(packs_registry: dict) -> set[str]:
    ids: set[str] = set()
    for entry in packs_registry.get("entries", []):
        if (
            isinstance(entry, dict)
            and entry.get("status") == "active"
            and isinstance(entry.get("id"), str)
            and entry["id"].strip()
        ):
            ids.add(entry["id"])
    return ids


def map_target(target: str, registry: dict) -> str | None:
    entries = registry.get("entries", [])
    for entry in entries:
        if isinstance(entry, dict) and entry.get("id") == target:
            return target
    matches: list[str] = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        adopted = entry.get("adopted_skills")
        if isinstance(adopted, list) and target in adopted:
            matches.append(entry.get("id"))
    if len(matches) != 1 or not isinstance(matches[0], str):
        return None
    return matches[0]


def build_usage(
    records: list[dict],
    full_registry: dict,
    packs_registry: dict,
    today: str | None = None,
) -> dict:
    generated = today if today is not None else datetime.datetime.now(datetime.timezone.utc).date().isoformat()
    if not _canonical_date(generated):
        raise UsageError(f"invalid today {generated!r}: expected YYYY-MM-DD")
    public = public_pack_ids(packs_registry)
    counts: dict[str, dict[str, int]] = {}
    for record in records:
        if not is_clean_run(record):
            continue
        pack_id = map_target(record["target"], full_registry)
        if pack_id is None or pack_id not in public:
            continue
        week = week_start(record["date"])
        weeks = counts.setdefault(pack_id, {})
        weeks[week] = weeks.get(week, 0) + 1
    packs = {
        pack_id: {"clean_runs": {week: counts[pack_id][week] for week in sorted(counts[pack_id])}}
        for pack_id in sorted(counts)
    }
    return {"generated": generated, "packs": packs}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Export sanitized weekly clean-run counts per public skill pack."
    )
    parser.add_argument("--scorecard", type=Path, required=True, help="private scorecard JSONL path")
    parser.add_argument("--registry", type=Path, required=True, help="private full registry JSON path")
    parser.add_argument("--packs", type=Path, default=Path("tools/registry.json"),
                        help="public packs registry JSON path")
    parser.add_argument("--out", type=Path, default=Path("docs/data/usage.json"),
                        help="output usage JSON path")
    parser.add_argument("--today", default=None, help="generated date YYYY-MM-DD (default: UTC today)")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        records = load_scorecard(args.scorecard)
        full_registry = load_registry(args.registry)
        packs_registry = load_registry(args.packs)
        usage = build_usage(records, full_registry, packs_registry, today=args.today)
        content = json.dumps(usage, indent=2) + "\n"
        radar.write_atomic(args.out, content)
    except (UsageError, OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
