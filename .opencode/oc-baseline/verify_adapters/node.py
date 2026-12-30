"""Built-in TypeScript/JavaScript verification adapter.

Reads the root package.json, selects the package manager from packageManager or
lockfiles, and plans the available quality scripts in a stable order:
typecheck -> lint -> test -> build. When no scripts match but tsconfig.json and a
local TypeScript install exist, runs the local compiler with --noEmit.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

ADAPTER_ID = "node"

MANAGERS = ("npm", "pnpm", "yarn", "bun")
SCRIPT_GROUPS = (
    ("typecheck", ("typecheck", "type-check")),
    ("lint", ("lint",)),
    ("test", ("test",)),
    ("build", ("build",)),
)


def _package_manager(root: Path, package_json: dict[str, Any]) -> str:
    declared = package_json.get("packageManager")
    if isinstance(declared, str) and not any(ch.isspace() for ch in declared):
        candidate = declared.split("@", 1)[0]
        if candidate in MANAGERS:
            return candidate
    if (root / "pnpm-lock.yaml").is_file():
        return "pnpm"
    if (root / "yarn.lock").is_file():
        return "yarn"
    if (root / "bun.lock").is_file() or (root / "bun.lockb").is_file():
        return "bun"
    return "npm"


def plan(root: Path, options: dict[str, Any]) -> list[dict[str, Any]]:
    """Return verification steps for a Node project rooted at root."""
    del options  # Reserved for future adapter options; the contract passes a dict.
    package_path = root / "package.json"
    if not package_path.is_file():
        return []

    try:
        package_json = json.loads(package_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot parse package.json: {exc}") from exc
    if not isinstance(package_json, dict):
        raise ValueError("package.json must contain a JSON object")

    scripts = package_json.get("scripts")
    if scripts is None:
        scripts = {}
    if not isinstance(scripts, dict):
        raise ValueError("package.json 'scripts' must be an object")

    manager = _package_manager(root, package_json)
    steps: list[dict[str, Any]] = []
    for group_name, candidates in SCRIPT_GROUPS:
        chosen = next(
            (
                name
                for name in candidates
                if isinstance(scripts.get(name), str) and scripts[name].strip()
            ),
            None,
        )
        if chosen is not None:
            steps.append({"name": f"node-{group_name}", "run": [manager, "run", chosen]})

    if steps:
        return steps

    tsc_entry = root / "node_modules" / "typescript" / "bin" / "tsc"
    if (root / "tsconfig.json").is_file() and tsc_entry.is_file():
        node_bin = shutil.which("node") or "node"
        return [{"name": "node-tsc", "run": [node_bin, str(tsc_entry), "--noEmit"]}]
    return []
