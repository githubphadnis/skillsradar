"""Built-in Python verification adapter.

Detects common Python project markers and plans a compile check plus the test,
lint, and type-check commands for tools whose configuration is present. Commands
use the `{python}` placeholder, which the gate expands to the project's `.venv`
interpreter when present (otherwise the interpreter running the gate). It never
installs tools; a configured tool that is missing fails loudly in the verifier.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

ADAPTER_ID = "python"

MARKER_FILES = (
    "pyproject.toml",
    "requirements.txt",
    "requirements-dev.txt",
    "requirements-test.txt",
    "setup.py",
    "setup.cfg",
    "tox.ini",
    "pytest.ini",
    ".python-version",
)
SYNTAX_HELPER = Path(__file__).resolve().with_name("_python_syntax.py")


def _detected(root: Path) -> bool:
    if any((root / name).exists() for name in MARKER_FILES):
        return True
    return any(path.is_file() for path in root.glob("*.py"))


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _has_tests(root: Path, pyproject_text: str) -> bool:
    if (root / "pytest.ini").is_file() or (root / "conftest.py").is_file():
        return True
    if "[tool.pytest" in pyproject_text:
        return True
    if (root / "tests").is_dir() or (root / "test").is_dir():
        return True
    if any(path.is_file() for path in root.glob("test_*.py")):
        return True
    if any(path.is_file() for path in root.glob("*_test.py")):
        return True
    for config_name, header in (("setup.cfg", "[tool:pytest]"), ("tox.ini", "[pytest]")):
        if header in _read_text(root / config_name):
            return True
    return False


def plan(root: Path, options: dict[str, Any]) -> list[dict[str, Any]]:
    """Return verification steps for a Python project rooted at root."""
    del options  # Reserved for future adapter options; the contract passes a dict.
    if not _detected(root):
        return []

    steps: list[dict[str, Any]] = [
        {
            "name": "python-syntax",
            "run": ["{python}", str(SYNTAX_HELPER), str(root)],
        }
    ]

    pyproject_text = _read_text(root / "pyproject.toml")
    setup_cfg_text = _read_text(root / "setup.cfg")
    tox_text = _read_text(root / "tox.ini")

    if (
        (root / "ruff.toml").is_file()
        or (root / ".ruff.toml").is_file()
        or "[tool.ruff" in pyproject_text
    ):
        steps.append({"name": "python-ruff", "run": ["{python}", "-m", "ruff", "check", "."]})

    if (
        (root / "mypy.ini").is_file()
        or (root / ".mypy.ini").is_file()
        or "[tool.mypy" in pyproject_text
        or "[mypy]" in setup_cfg_text
    ):
        steps.append({"name": "python-mypy", "run": ["{python}", "-m", "mypy", "."]})

    if (root / "pyrightconfig.json").is_file() or "[tool.pyright" in pyproject_text:
        steps.append({"name": "python-pyright", "run": ["pyright"]})

    if _has_tests(root, pyproject_text):
        steps.append({"name": "python-pytest", "run": ["{python}", "-m", "pytest", "-q"]})

    return steps
