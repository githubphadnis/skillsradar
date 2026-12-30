#!/usr/bin/env python3
"""Compile Python files under a project root without writing bytecode.

Used by the built-in python verification adapter. Exits 1 with file:line errors on
syntax or decoding failures, 0 when every discovered file compiles.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

SKIP_DIRS = {
    "__pycache__",
    "node_modules",
    "venv",
    "env",
    "build",
    "dist",
    "site-packages",
    "htmlcov",
}


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: _python_syntax.py ROOT", file=sys.stderr)
        return 2
    root = Path(argv[1]).resolve()
    if not root.is_dir():
        print(f"error: root is not a directory: {root}", file=sys.stderr)
        return 2

    failures: list[str] = []
    checked = 0
    for dirpath, dirnames, filenames in os.walk(root):
        current = Path(dirpath)
        dirnames[:] = sorted(
            name
            for name in dirnames
            if name not in SKIP_DIRS and not name.startswith(".") and not (current / name).is_symlink()
        )
        for filename in sorted(filenames):
            if not filename.endswith(".py"):
                continue
            path = current / filename
            rel = path.relative_to(root).as_posix()
            checked += 1
            try:
                compile(path.read_bytes(), rel, "exec")
            except SyntaxError as exc:
                lineno = exc.lineno if exc.lineno is not None else 0
                failures.append(f"{rel}:{lineno}: {exc.msg}")
            except (OSError, ValueError) as exc:
                failures.append(f"{rel}:0: {exc}")

    if failures:
        print("python syntax check failed:")
        for failure in failures:
            print(f"  {failure}")
        return 1
    print(f"syntax ok: {checked} file(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
