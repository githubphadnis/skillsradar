#!/usr/bin/env python3
"""Durable error and infra learnings ledger for the OC Baseline `oc-learnings` skill.

Standard library only (Python 3.9+). Writes UTF-8 with LF newlines on every platform.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

ENV_DIR = "OC_LEARNINGS_DIR"
LEDGER_NAME = "ledger.jsonl"
DIGEST_NAME = "LEARNINGS.md"
STATUSES = ("fixed", "open", "caveat")
OPEN_STATUSES = ("open", "caveat")
AREA_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
ENTRY_KEYS = (
    "id",
    "ts",
    "project",
    "area",
    "class",
    "symptom",
    "cause",
    "fix",
    "rule",
    "status",
    "source",
)


class LearnError(Exception):
    """A user-facing error that maps to exit code 2."""


def warn(message: str) -> None:
    print(f"warning: {message}", file=sys.stderr)


def collapse(text: str) -> str:
    return " ".join(text.split())


def clean_arg(value: str) -> str:
    """Strip a CLI value; wrappers may deliver literal quotes for an empty argument."""
    text = value.strip()
    if text in ('""', "''"):
        return ""
    return text


def normalize_phrase(text: str) -> str:
    return collapse(text).lower()


def entry_id(area: str, class_name: str, symptom: str) -> str:
    key = f"{normalize_phrase(area)}|{normalize_phrase(class_name)}|{normalize_phrase(symptom)}"
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:8]


def resolve_dir(value: str | None) -> Path:
    raw = value or os.environ.get(ENV_DIR)
    if raw:
        return Path(raw).expanduser()
    return Path.home() / ".config" / "opencode" / "oc-learnings"


def field(entry: dict[str, Any], key: str) -> str:
    value = entry.get(key, "")
    return "" if value is None else str(value)


def load_entries(directory: Path, warn_missing: bool) -> list[dict[str, Any]]:
    path = directory / LEDGER_NAME
    if not path.exists():
        if warn_missing:
            warn(f"ledger not found at {path}; treating as empty")
        return []
    try:
        raw = path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        raise LearnError(f"cannot read ledger {path}: {exc}") from exc
    entries: list[dict[str, Any]] = []
    for lineno, line in enumerate(raw.splitlines(), 1):
        if not line.strip():
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError as exc:
            warn(f"skipping malformed ledger line {lineno}: {exc.msg}")
            continue
        if not isinstance(item, dict) or not isinstance(item.get("id"), str) or not item["id"].strip():
            warn(f"skipping malformed ledger line {lineno}: missing string id")
            continue
        entries.append(item)
    return entries


def parse_timestamp(value: str) -> datetime | None:
    text = value.strip()
    if not text:
        return None
    if text.endswith(("Z", "z")):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def parse_cutoff(value: str, now: datetime) -> datetime:
    text = clean_arg(value)
    if not text:
        raise LearnError(
            "--since must be a non-empty date, ISO timestamp, duration (Nm/Nh/Nd), or 'today'"
        )
    if text.lower() == "today":
        return now.replace(hour=0, minute=0, second=0, microsecond=0)
    match = re.fullmatch(r"(\d+)([mhd])", text, re.IGNORECASE)
    if match:
        amount = int(match.group(1))
        unit = match.group(2).lower()
        delta = {
            "m": timedelta(minutes=amount),
            "h": timedelta(hours=amount),
            "d": timedelta(days=amount),
        }[unit]
        return now - delta
    parsed = parse_timestamp(text)
    if parsed is None:
        raise LearnError(
            f"invalid --since value {value!r}; use YYYY-MM-DD, ISO UTC timestamp, Nm/Nh/Nd, or 'today'"
        )
    return parsed


def format_ts(value: datetime) -> str:
    return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def compute_candidates(
    entries: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    pending = [entry for entry in entries if not field(entry, "promoted_to").strip()]
    pending.sort(key=lambda entry: (field(entry, "ts"), field(entry, "id")))
    by_class: dict[str, list[dict[str, Any]]] = {}
    for entry in pending:
        by_class.setdefault(field(entry, "class") or "uncategorized", []).append(entry)
    repeated: list[dict[str, Any]] = []
    for class_name in sorted(by_class):
        group = by_class[class_name]
        if len(group) >= 2:
            repeated.append({"class": class_name, "ids": [field(entry, "id") for entry in group]})
    missing = [entry for entry in pending if not field(entry, "rule").strip()]
    return repeated, missing


def atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_name: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            "w",
            encoding="utf-8",
            newline="\n",
            dir=str(path.parent),
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as handle:
            tmp_name = handle.name
            handle.write(text)
        os.replace(tmp_name, path)
        tmp_name = None
    except OSError as exc:
        raise LearnError(f"cannot write {path}: {exc}") from exc
    finally:
        if tmp_name:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass


def render_digest(entries: list[dict[str, Any]]) -> str:
    def sort_key(entry: dict[str, Any]) -> tuple[str, str, str, str]:
        return (
            field(entry, "area"),
            field(entry, "class"),
            field(entry, "ts"),
            field(entry, "id"),
        )

    ordered = sorted(entries, key=sort_key)
    lines = ["# OC Baseline Learnings Digest", "", f"Entries: {len(ordered)}", ""]
    current_area: str | None = None
    group_key: tuple[str, str] | None = None
    for entry in ordered:
        area = field(entry, "area") or "unknown"
        class_name = field(entry, "class") or "uncategorized"
        if group_key != (area, class_name):
            if current_area != area:
                lines.append(f"## {area}")
                lines.append("")
                current_area = area
            lines.append(f"### {class_name}")
            lines.append("")
            group_key = (area, class_name)
        status = field(entry, "status") or "open"
        lines.append(f"- **{field(entry, 'symptom')}** (status: `{status}`, id: `{field(entry, 'id')}`)")
        lines.append(f"  - Cause: {field(entry, 'cause') or '-'}")
        lines.append(f"  - Fix: {field(entry, 'fix') or '-'}")
        lines.append(f"  - Rule: {field(entry, 'rule') or '(none yet - promotion candidate)'}")
        source = field(entry, "source")
        if source:
            lines.append(f"  - Source: {source}")
        promoted = field(entry, "promoted_to")
        if promoted:
            lines.append(f"  - Promoted to: {promoted}")
        lines.append("")
    return "\n".join(lines).rstrip("\n") + "\n"


def write_digest(directory: Path, entries: list[dict[str, Any]]) -> Path:
    path = directory / DIGEST_NAME
    atomic_write(path, render_digest(entries))
    return path


def cmd_add(args: argparse.Namespace) -> int:
    directory = resolve_dir(args.dir)
    area = normalize_phrase(clean_arg(args.area))
    class_name = normalize_phrase(clean_arg(args.class_name))
    symptom = collapse(clean_arg(args.symptom))
    cause = collapse(clean_arg(args.cause))
    fix = collapse(clean_arg(args.fix))
    rule = collapse(clean_arg(args.rule))
    source = collapse(clean_arg(args.source))
    required = (
        ("--area", area),
        ("--class", class_name),
        ("--symptom", symptom),
        ("--cause", cause),
        ("--fix", fix),
    )
    missing = [name for name, value in required if not value]
    if missing:
        raise LearnError(f"missing required value(s): {', '.join(missing)}")
    if not AREA_RE.match(area):
        raise LearnError(f"--area must be a lowercase slug such as 'setup' or 'verify': {area!r}")
    project = collapse(clean_arg(args.project)) or Path.cwd().name or "unknown"

    eid = entry_id(area, class_name, symptom)
    existing = load_entries(directory, warn_missing=False)
    if any(field(entry, "id") == eid for entry in existing):
        print(f"duplicate {eid}")
        return 0

    entry = {
        "id": eid,
        "ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "project": project,
        "area": area,
        "class": class_name,
        "symptom": symptom,
        "cause": cause,
        "fix": fix,
        "rule": rule,
        "status": args.status,
        "source": source,
    }
    # shortcut: single-writer ledger (plain append + atomic rewrite); add file locking if parallel writers share a dir.
    ledger_path = directory / LEDGER_NAME
    try:
        directory.mkdir(parents=True, exist_ok=True)
        prefix = ""
        if ledger_path.exists() and ledger_path.stat().st_size > 0:
            if ledger_path.read_bytes()[-1:] != b"\n":
                prefix = "\n"
        with ledger_path.open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(prefix + json.dumps(entry, ensure_ascii=False) + "\n")
    except OSError as exc:
        raise LearnError(f"cannot append to ledger {ledger_path}: {exc}") from exc
    write_digest(directory, existing + [entry])
    print(f"added {eid}")
    return 0


def cmd_list(args: argparse.Namespace) -> int:
    directory = resolve_dir(args.dir)
    entries = load_entries(directory, warn_missing=True)
    area_filter = normalize_phrase(clean_arg(args.area))
    class_filter = normalize_phrase(clean_arg(args.class_name))
    query = collapse(clean_arg(args.query)).lower()
    rows: list[dict[str, Any]] = []
    for entry in entries:
        if area_filter and normalize_phrase(field(entry, "area")) != area_filter:
            continue
        if class_filter and normalize_phrase(field(entry, "class")) != class_filter:
            continue
        if args.open_only and field(entry, "status") not in OPEN_STATUSES:
            continue
        if query:
            haystack = " ".join(field(entry, key) for key in ("symptom", "cause", "fix", "rule")).lower()
            if query not in haystack:
                continue
        rows.append(entry)
    rows.sort(key=lambda entry: (field(entry, "ts"), field(entry, "id")))
    if not rows:
        print("no entries")
        return 0
    print("id\tstatus\tarea\tclass\tsymptom\trule")
    for entry in rows:
        cells = (
            field(entry, "id"),
            field(entry, "status"),
            field(entry, "area"),
            field(entry, "class"),
            field(entry, "symptom"),
            field(entry, "rule") or "-",
        )
        print("\t".join(collapse(cell) for cell in cells))
    return 0


def cmd_candidates(args: argparse.Namespace) -> int:
    directory = resolve_dir(args.dir)
    entries = load_entries(directory, warn_missing=True)
    repeated, missing = compute_candidates(entries)
    if not repeated and not missing:
        print("no candidates")
        return 0
    for item in repeated:
        ids = ", ".join(item["ids"])
        print(f"repeated class: {item['class']} ({len(item['ids'])} entries): {ids}")
    for entry in missing:
        print(f"missing rule: {field(entry, 'id')} ({field(entry, 'class')}): {field(entry, 'symptom')}")
    return 0


def cmd_audit(args: argparse.Namespace) -> int:
    now = datetime.now(timezone.utc).replace(microsecond=0)
    cutoff = parse_cutoff(args.since, now) if args.since is not None else None
    directory = resolve_dir(args.dir)
    entries = load_entries(directory, warn_missing=True)
    since_iso = format_ts(cutoff) if cutoff is not None else None
    since_entries: list[dict[str, Any]] = []
    if cutoff is not None:
        for entry in entries:
            parsed = parse_timestamp(field(entry, "ts"))
            if parsed is not None and parsed >= cutoff:
                since_entries.append(entry)
        since_entries.sort(
            key=lambda entry: (
                parse_timestamp(field(entry, "ts")) or now,
                field(entry, "id"),
            )
        )
    open_count = sum(1 for entry in entries if field(entry, "status") in OPEN_STATUSES)
    promoted_count = sum(1 for entry in entries if field(entry, "promoted_to").strip())
    repeated, missing = compute_candidates(entries)
    candidate_count = len(repeated) + len(missing)
    warning = None
    if cutoff is not None and not since_entries:
        warning = f"no learnings recorded since {since_iso}"
        warn(warning)
    if args.json_output:
        payload = {
            "ledger": str(directory / LEDGER_NAME),
            "total": len(entries),
            "since": since_iso,
            "since_count": len(since_entries),
            "since_entries": [
                {
                    "id": field(entry, "id"),
                    "area": field(entry, "area"),
                    "class": field(entry, "class"),
                    "symptom": field(entry, "symptom"),
                    "ts": field(entry, "ts"),
                }
                for entry in since_entries
            ],
            "open_count": open_count,
            "promoted_count": promoted_count,
            "candidates": {
                "repeated_classes": repeated,
                "missing_rule": [field(entry, "id") for entry in missing],
            },
            "candidate_count": candidate_count,
            "warning": warning,
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"ledger: {directory / LEDGER_NAME}")
        print(f"total: {len(entries)}")
        if since_iso is not None:
            print(f"since {since_iso}: {len(since_entries)} entries")
            for entry in since_entries:
                cells = (
                    field(entry, "id"),
                    field(entry, "area"),
                    field(entry, "class"),
                    field(entry, "symptom"),
                )
                print("  " + "\t".join(collapse(cell) or "-" for cell in cells))
        print(f"open/caveat: {open_count}")
        print(f"promoted: {promoted_count}")
        print(f"candidates: {candidate_count}")
        for item in repeated:
            ids = ", ".join(item["ids"])
            print(f"  repeated class: {item['class']} ({len(item['ids'])} entries): {ids}")
        for entry in missing:
            print(f"  missing rule: {field(entry, 'id')} ({field(entry, 'class')}): {field(entry, 'symptom')}")
        if candidate_count == 0:
            print("  no candidates")
    if args.fail_if_none and cutoff is not None and not since_entries:
        return 1
    return 0


def cmd_promote(args: argparse.Namespace) -> int:
    directory = resolve_dir(args.dir)
    owner = collapse(clean_arg(args.to))
    if not owner:
        raise LearnError("--to must be a non-empty owning path")
    entries = load_entries(directory, warn_missing=False)
    target_id = clean_arg(args.id).lower()
    updated_entries: list[dict[str, Any]] = []
    matched = False
    for entry in entries:
        if field(entry, "id") == target_id:
            matched = True
            updated = {key: field(entry, key) for key in ENTRY_KEYS}
            updated["status"] = field(entry, "status") or "open"
            updated["promoted_to"] = owner
            updated_entries.append(updated)
        else:
            updated_entries.append(entry)
    if not matched:
        raise LearnError(f"unknown entry id: {args.id}")
    ledger_text = "".join(json.dumps(entry, ensure_ascii=False) + "\n" for entry in updated_entries)
    atomic_write(directory / LEDGER_NAME, ledger_text)
    write_digest(directory, updated_entries)
    print(f"promoted {target_id} -> {owner}")
    return 0


def cmd_digest(args: argparse.Namespace) -> int:
    directory = resolve_dir(args.dir)
    entries = load_entries(directory, warn_missing=True)
    path = write_digest(directory, entries)
    print(f"digest {path} ({len(entries)} entries)")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="learn.py",
        description="Maintain the OC Baseline error and infra learnings ledger.",
    )
    sub = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")

    add = sub.add_parser("add", help="record one learning entry")
    add.add_argument("--area", required=True, help="lowercase area slug, e.g. setup, verify, docker")
    add.add_argument("--class", dest="class_name", required=True, help="short reusable failure class")
    add.add_argument("--symptom", required=True, help="what was observed")
    add.add_argument("--cause", required=True, help="root cause")
    add.add_argument("--fix", required=True, help="what resolved it")
    add.add_argument("--rule", default="", help="generalizable rule; empty means not yet promoted")
    add.add_argument("--status", choices=STATUSES, default="fixed", help="entry status (default: fixed)")
    add.add_argument("--source", default="", help="path:line or URL evidence; never a secret value")
    add.add_argument("--project", default="", help="project name (default: current directory name)")
    add.add_argument("--dir", default=None, help="ledger directory override (default: OC_LEARNINGS_DIR or ~/.config/opencode/oc-learnings)")
    add.set_defaults(func=cmd_add)

    listing = sub.add_parser("list", help="list ledger entries")
    listing.add_argument("--area", default="", help="filter by area")
    listing.add_argument("--class", dest="class_name", default="", help="filter by class")
    listing.add_argument("--open", dest="open_only", action="store_true", help="only open or caveat entries")
    listing.add_argument("--query", default="", help="case-insensitive substring over symptom, cause, fix, rule")
    listing.add_argument("--dir", default=None, help="ledger directory override (default: OC_LEARNINGS_DIR or ~/.config/opencode/oc-learnings)")
    listing.set_defaults(func=cmd_list)

    candidates = sub.add_parser("candidates", help="show repeated classes and entries with an empty rule")
    candidates.add_argument("--dir", default=None, help="ledger directory override (default: OC_LEARNINGS_DIR or ~/.config/opencode/oc-learnings)")
    candidates.set_defaults(func=cmd_candidates)

    audit = sub.add_parser(
        "audit",
        help="summarize the ledger for task close-out: recent entries, open/promoted counts, and candidates",
    )
    audit.add_argument("--since", default=None, help="cutoff: YYYY-MM-DD, ISO timestamp, Nm/Nh/Nd, or today (UTC)")
    audit.add_argument("--json", dest="json_output", action="store_true", help="emit machine-readable JSON")
    audit.add_argument(
        "--fail-if-none",
        action="store_true",
        help="with --since, exit 1 when no entries are recorded since the cutoff",
    )
    audit.add_argument("--dir", default=None, help="ledger directory override (default: OC_LEARNINGS_DIR or ~/.config/opencode/oc-learnings)")
    audit.set_defaults(func=cmd_audit)

    promote = sub.add_parser("promote", help="mark an entry as promoted to an owning file")
    promote.add_argument("id", help="entry id")
    promote.add_argument("--to", required=True, help="owning file the rule was merged into")
    promote.add_argument("--dir", default=None, help="ledger directory override (default: OC_LEARNINGS_DIR or ~/.config/opencode/oc-learnings)")
    promote.set_defaults(func=cmd_promote)

    digest = sub.add_parser("digest", help="regenerate LEARNINGS.md from the ledger")
    digest.add_argument("--dir", default=None, help="ledger directory override (default: OC_LEARNINGS_DIR or ~/.config/opencode/oc-learnings)")
    digest.set_defaults(func=cmd_digest)
    return parser


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(errors="replace")
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except LearnError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
