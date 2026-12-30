#!/usr/bin/env python3
"""OC Baseline deterministic verification gate.

Plans sequential verification steps from stack adapters plus explicit project
commands for the current working directory (or --root), runs them from that
project root without a shell, and reports exact exit codes and captured output.
Project config and adapters live under <root>/.opencode/oc-baseline and fall
back to the tool's shipped defaults. Standard library only; never installs
tools or edits project code.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

TOOL_DIR = Path(__file__).resolve().parent
SHIPPED_ADAPTERS_DIR = TOOL_DIR / "verify_adapters"
SHIPPED_CONFIG_PATH = TOOL_DIR / "verify.json"
PROJECT_CONFIG_REL = Path(".opencode") / "oc-baseline" / "verify.json"
PROJECT_ADAPTERS_REL = Path(".opencode") / "oc-baseline" / "verify_adapters"
DEFAULT_TIMEOUT_SECONDS = 300.0
MAX_CAPTURE_CHARS = 20000
ADAPTER_ID_RE = re.compile(r"^[a-z][a-z0-9_]*$")
DEFAULT_ADAPTERS = ["python", "node"]
STEP_KEYS = {"name", "run", "cwd", "timeout_seconds", "env"}
CONFIG_KEYS = {"schema_version", "adapters", "commands", "options"}


class ConfigError(Exception):
    """A user-facing configuration or planning error (exit code 2)."""


def _decode(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return str(value)


def _cap(text: str, limit: int = MAX_CAPTURE_CHARS) -> str:
    if len(text) <= limit:
        return text
    return f"... [truncated {len(text) - limit} chars]\n" + text[-limit:]


def _positive_number(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ConfigError(f"{label} must be a positive number")
    number = float(value)
    if not math.isfinite(number) or number <= 0:
        raise ConfigError(f"{label} must be a finite positive number")
    return number


def resolve_python(root: Path) -> str:
    """Prefer a project-local .venv interpreter when present, else sys.executable."""
    candidates = [
        root / ".venv" / "Scripts" / "python.exe",
        root / ".venv" / "bin" / "python",
    ]
    for candidate in candidates:
        if candidate.is_file():
            return os.fspath(candidate)
    return sys.executable


def _adapters_in(directory: Path) -> dict[str, Path]:
    if not directory.is_dir():
        return {}
    found: dict[str, Path] = {}
    for path in sorted(directory.glob("*.py")):
        stem = path.stem
        if stem.startswith("_") or stem == "__init__":
            continue
        found[stem] = path
    return found


def discover_adapters(root: Path) -> dict[str, Path]:
    """Merge tool-shipped adapters with project adapters (project wins on duplicate IDs)."""
    found = _adapters_in(SHIPPED_ADAPTERS_DIR)
    found.update(_adapters_in(root / PROJECT_ADAPTERS_REL))
    return found


def load_config(root: Path) -> dict[str, Any]:
    """Load the project's verify.json, falling back to the tool's shipped config, then defaults."""
    config_path = root / PROJECT_CONFIG_REL
    if not config_path.is_file():
        config_path = SHIPPED_CONFIG_PATH
    if not config_path.is_file():
        return {"schema_version": 1, "adapters": list(DEFAULT_ADAPTERS), "commands": [], "options": {}}
    try:
        raw = json.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ConfigError(f"cannot read verify.json: {exc}") from exc
    if not isinstance(raw, dict):
        raise ConfigError("verify.json must contain a JSON object")
    unknown = sorted(set(raw) - CONFIG_KEYS)
    if unknown:
        raise ConfigError(f"verify.json has unknown key(s): {', '.join(unknown)}")
    schema_version = raw.get("schema_version", 1)
    if isinstance(schema_version, bool) or schema_version != 1:
        raise ConfigError("verify.json schema_version must be 1")

    adapters = raw.get("adapters", list(DEFAULT_ADAPTERS))
    if not isinstance(adapters, list) or not all(isinstance(item, str) for item in adapters):
        raise ConfigError("verify.json adapters must be a list of adapter IDs")
    if len(set(adapters)) != len(adapters):
        raise ConfigError("verify.json adapters contains duplicate IDs")
    for adapter_id in adapters:
        if not ADAPTER_ID_RE.match(adapter_id):
            raise ConfigError(f"invalid adapter ID {adapter_id!r}")

    commands = raw.get("commands", [])
    if not isinstance(commands, list):
        raise ConfigError("verify.json commands must be a list")

    options = raw.get("options", {})
    if not isinstance(options, dict):
        raise ConfigError("verify.json options must be an object keyed by adapter ID")
    for adapter_id, adapter_options in options.items():
        if not isinstance(adapter_id, str) or not isinstance(adapter_options, dict):
            raise ConfigError("verify.json options must map adapter IDs to objects")

    return {
        "schema_version": 1,
        "adapters": adapters,
        "commands": commands,
        "options": options,
    }


def normalize_step(
    raw: Any,
    adapter: str,
    root: Path,
    index: int,
    timeout_override: float | None,
    python_exe: str,
) -> dict[str, Any]:
    label = f"{adapter} step {index}" if adapter != "custom" else f"custom command {index}"
    if not isinstance(raw, dict):
        raise ConfigError(f"{label} must be an object")
    unknown = sorted(set(raw) - STEP_KEYS)
    if unknown:
        raise ConfigError(f"{label} has unknown key(s): {', '.join(unknown)}")

    name = raw.get("name")
    if not isinstance(name, str) or not name.strip():
        raise ConfigError(f"{label} needs a non-empty 'name'")
    name = name.strip()

    run = raw.get("run")
    if not isinstance(run, list) or not run:
        raise ConfigError(f"{label} needs a non-empty 'run' array of strings")
    for arg in run:
        if not isinstance(arg, str) or arg == "":
            raise ConfigError(f"{label} 'run' entries must be non-empty strings")
    expanded_run = [arg.replace("{python}", python_exe) for arg in run]

    cwd_raw = raw.get("cwd", ".")
    if not isinstance(cwd_raw, str) or not cwd_raw.strip():
        raise ConfigError(f"{label} 'cwd' must be a non-empty relative path")
    cwd_path = Path(cwd_raw).expanduser()
    if cwd_path.is_absolute():
        cwd = cwd_path.resolve()
    else:
        cwd = (root / cwd_path).resolve()
    if cwd != root and root not in cwd.parents:
        raise ConfigError(f"{label} 'cwd' escapes the project root: {cwd_raw!r}")

    if timeout_override is not None:
        timeout = timeout_override
    else:
        timeout = _positive_number(raw.get("timeout_seconds", DEFAULT_TIMEOUT_SECONDS), f"{label} timeout_seconds")

    env_raw = raw.get("env", {})
    if not isinstance(env_raw, dict) or not all(
        isinstance(key, str) and isinstance(value, str) for key, value in env_raw.items()
    ):
        raise ConfigError(f"{label} 'env' must be an object mapping strings to strings")

    return {
        "name": name,
        "adapter": adapter,
        "run": expanded_run,
        "cwd": cwd,
        "timeout_seconds": timeout,
        "env": dict(env_raw),
    }


def _load_adapter(adapter_id: str, path: Path) -> Any:
    module_name = f"oc_verify_adapter_{adapter_id}"
    spec = importlib.util.spec_from_file_location(module_name, path)
    if spec is None or spec.loader is None:
        raise ConfigError(f"cannot load adapter '{adapter_id}' from {path}")
    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
    except Exception as exc:  # noqa: BLE001 - surface adapter import failures as config errors
        raise ConfigError(f"adapter '{adapter_id}' failed to import: {type(exc).__name__}: {exc}") from exc
    if getattr(module, "ADAPTER_ID", None) != adapter_id:
        raise ConfigError(f"adapter '{adapter_id}' must define ADAPTER_ID = {adapter_id!r}")
    if not callable(getattr(module, "plan", None)):
        raise ConfigError(f"adapter '{adapter_id}' must define a callable plan(root, options)")
    return module


def build_plan(root: Path, timeout_override: float | None) -> list[dict[str, Any]]:
    config = load_config(root)
    available = discover_adapters(root)
    options: dict[str, Any] = config["options"]
    python_exe = resolve_python(root)
    steps: list[dict[str, Any]] = []

    for adapter_id in config["adapters"]:
        path = available.get(adapter_id)
        if path is None:
            known = ", ".join(sorted(available)) or "<none>"
            raise ConfigError(f"unknown adapter '{adapter_id}'; available adapters: {known}")
        module = _load_adapter(adapter_id, path)
        try:
            planned = module.plan(root, dict(options.get(adapter_id, {})))
        except ConfigError:
            raise
        except Exception as exc:  # noqa: BLE001 - adapter failures are configuration errors
            raise ConfigError(f"adapter '{adapter_id}' failed while planning: {type(exc).__name__}: {exc}") from exc
        if not isinstance(planned, list):
            raise ConfigError(f"adapter '{adapter_id}' plan() must return a list of step objects")
        for index, raw_step in enumerate(planned, start=1):
            steps.append(normalize_step(raw_step, adapter_id, root, index, timeout_override, python_exe))

    for index, raw_command in enumerate(config["commands"], start=1):
        steps.append(normalize_step(raw_command, "custom", root, index, timeout_override, python_exe))

    seen: set[str] = set()
    for step in steps:
        if step["name"] in seen:
            raise ConfigError(f"duplicate verification step name: {step['name']!r}")
        seen.add(step["name"])
    return steps


def resolve_command(argv: list[str]) -> list[str]:
    """Resolve the executable through PATH (including .cmd/.bat shims on Windows)."""
    resolved = shutil.which(argv[0])
    if resolved is None:
        candidate = Path(argv[0]).expanduser()
        if candidate.is_file():
            resolved = os.fspath(candidate)
    if resolved is None:
        return list(argv)
    return [resolved, *argv[1:]]


def execute_step(step: dict[str, Any]) -> dict[str, Any]:
    start = time.monotonic()
    env = os.environ.copy()
    env.update(step["env"])
    command = resolve_command(step["run"])
    status = "error"
    exit_code: int | None = None
    stdout = ""
    stderr = ""
    try:
        completed = subprocess.run(
            command,
            cwd=os.fspath(step["cwd"]),
            env=env,
            shell=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=step["timeout_seconds"],
        )
        stdout = completed.stdout or ""
        stderr = completed.stderr or ""
        exit_code = completed.returncode
        status = "passed" if exit_code == 0 else "failed"
    except subprocess.TimeoutExpired as exc:
        stdout = _decode(exc.stdout)
        stderr = _decode(exc.stderr)
        if stderr and not stderr.endswith("\n"):
            stderr += "\n"
        stderr += f"[oc-baseline] step timed out after {step['timeout_seconds']:g}s and was terminated\n"
        status = "timed_out"
    except FileNotFoundError as exc:
        stderr = f"executable or working directory not found: {exc}\n"
        status = "error"
    except (OSError, ValueError) as exc:
        stderr = f"failed to start step: {type(exc).__name__}: {exc}\n"
        status = "error"
    duration_ms = int(round((time.monotonic() - start) * 1000))
    return {
        "name": step["name"],
        "adapter": step["adapter"],
        "command": command,
        "cwd": os.fspath(step["cwd"]),
        "status": status,
        "exit_code": exit_code,
        "duration_ms": duration_ms,
        "stdout": stdout,
        "stderr": stderr,
    }


def summarize(results: list[dict[str, Any]]) -> dict[str, int]:
    return {
        "total": len(results),
        "passed": sum(1 for item in results if item["status"] == "passed"),
        "failed": sum(1 for item in results if item["status"] == "failed"),
        "errors": sum(1 for item in results if item["status"] == "error"),
        "timed_out": sum(1 for item in results if item["status"] == "timed_out"),
    }


def emit_config_error(message: str, root: Path, json_mode: bool) -> int:
    report = {
        "schema_version": 1,
        "root": os.fspath(root),
        "status": "config_error",
        "ok": False,
        "error": message,
        "summary": {"total": 0, "passed": 0, "failed": 0, "errors": 0, "timed_out": 0},
        "steps": [],
    }
    if json_mode:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    print(f"error: {message}", file=sys.stderr)
    return 2


def display_cwd(cwd: Path, root: Path) -> str:
    try:
        relative = cwd.relative_to(root)
    except ValueError:
        return os.fspath(cwd)
    return "." if relative == Path(".") else relative.as_posix()


def list_plan(steps: list[dict[str, Any]], root: Path, json_mode: bool) -> int:
    if json_mode:
        payload = {
            "schema_version": 1,
            "root": os.fspath(root),
            "status": "listed",
            "steps": [
                {
                    "name": step["name"],
                    "adapter": step["adapter"],
                    "command": list(step["run"]),
                    "cwd": os.fspath(step["cwd"]),
                    "timeout_seconds": step["timeout_seconds"],
                }
                for step in steps
            ],
        }
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    print(f"Verification plan for {root}")
    if not steps:
        print("No verification steps detected. Add adapters or commands in .opencode/oc-baseline/verify.json.")
        return 0
    for index, step in enumerate(steps, start=1):
        print(f"{index}. {step['name']} [{step['adapter']}] timeout={step['timeout_seconds']:g}s")
        print(f"   cwd: {display_cwd(step['cwd'], root)}")
        print(f"   argv: {json.dumps(step['run'])}")
    return 0


def run_plan(steps: list[dict[str, Any]], root: Path, json_mode: bool, keep_going: bool = False) -> int:
    if not steps:
        report = {
            "schema_version": 1,
            "root": os.fspath(root),
            "status": "no_steps",
            "ok": False,
            "summary": summarize([]),
            "steps": [],
        }
        if json_mode:
            print(json.dumps(report, indent=2, ensure_ascii=False))
        else:
            print(f"Verification root: {root}")
            print("NOT VERIFIED: no verification steps were detected or configured.")
            print("Configure adapters/commands in .opencode/oc-baseline/verify.json.")
        return 2

    results: list[dict[str, Any]] = []
    if not json_mode:
        print(f"OC Baseline verification: {root}")
        print(f"Plan: {len(steps)} step(s)")
        sys.stdout.flush()

    for index, step in enumerate(steps, start=1):
        if not json_mode:
            print("")
            print(f"[{index}/{len(steps)}] {step['name']} ({step['adapter']})")
            print(f"  cwd: {display_cwd(step['cwd'], root)}")
            print(f"  argv: {json.dumps(step['run'])}")
            print(f"  timeout: {step['timeout_seconds']:g}s")
            sys.stdout.flush()
        result = execute_step(step)
        results.append(result)
        if not json_mode:
            if result["stdout"].strip():
                for line in _cap(result["stdout"]).rstrip().splitlines():
                    print(f"  | {line}")
            if result["stderr"].strip():
                for line in _cap(result["stderr"]).rstrip().splitlines():
                    print(f"  ! {line}")
            code_note = f"exit {result['exit_code']}" if result["exit_code"] is not None else "no exit code"
            print(f"  {result['status'].upper()} in {result['duration_ms']} ms ({code_note})")
            sys.stdout.flush()
        if result["status"] != "passed" and not keep_going:
            break

    summary = summarize(results)
    all_passed = summary["passed"] == len(results) and len(results) == len(steps)
    status = "passed" if all_passed else "failed"
    report = {
        "schema_version": 1,
        "root": os.fspath(root),
        "status": status,
        "ok": all_passed,
        "summary": summary,
        "steps": [
            {**item, "stdout": _cap(item["stdout"]), "stderr": _cap(item["stderr"])}
            for item in results
        ],
    }
    if json_mode:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        executed_note = f"{len(results)} of {len(steps)} planned step(s) executed"
        print("")
        print(
            f"Summary: {summary['passed']} passed, {summary['failed']} failed, "
            f"{summary['errors']} error(s), {summary['timed_out']} timed out ({executed_note})"
        )
    return 0 if all_passed else 1


def positive_float(value: str) -> float:
    try:
        number = float(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be a positive number") from exc
    if not math.isfinite(number) or number <= 0:
        raise argparse.ArgumentTypeError("must be a positive number")
    return number


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run the OC Baseline deterministic verification gate.")
    parser.add_argument("--root", type=Path, help="project root to verify (default: current working directory)")
    parser.add_argument("--list", action="store_true", help="list planned steps without running them")
    parser.add_argument("--json", action="store_true", help="emit one machine-readable JSON document on stdout")
    parser.add_argument("--keep-going", action="store_true", help="continue running remaining steps after a failure")
    parser.add_argument("--timeout", type=positive_float, metavar="SECONDS", help="override the timeout for every step")
    parser.add_argument("--step", action="append", default=[], metavar="NAME", help="run only this named step (repeatable)")
    return parser


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError, AttributeError):
                pass
    parser = build_parser()
    args = parser.parse_args(argv)
    root = (args.root.expanduser() if args.root is not None else Path.cwd()).resolve()
    try:
        if not root.is_dir():
            raise ConfigError(f"project root is not a directory: {root}")
        steps = build_plan(root, args.timeout)
        if args.step:
            requested_errors = [name for name in args.step if name not in {step["name"] for step in steps}]
            if requested_errors:
                known = ", ".join(step["name"] for step in steps) or "<none>"
                raise ConfigError(
                    f"unknown --step value(s): {', '.join(requested_errors)}; planned steps: {known}"
                )
            wanted = set(args.step)
            steps = [step for step in steps if step["name"] in wanted]
        if args.list:
            return list_plan(steps, root, args.json)
        return run_plan(steps, root, args.json, keep_going=args.keep_going)
    except ConfigError as exc:
        return emit_config_error(str(exc), root, args.json)


if __name__ == "__main__":
    raise SystemExit(main())
