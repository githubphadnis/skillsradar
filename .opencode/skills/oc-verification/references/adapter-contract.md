# Verification configuration and adapter contract

## `verify.json`

Location: `<project>/.opencode/oc-baseline/verify.json` (optional; overrides the gate's shipped
default config).

```json
{
  "schema_version": 1,
  "adapters": ["python", "node"],
  "commands": [
    {
      "name": "go-test",
      "run": ["go", "test", "./..."],
      "cwd": ".",
      "timeout_seconds": 300,
      "env": { "CGO_ENABLED": "0" }
    }
  ],
  "options": {}
}
```

Field rules:

- `schema_version` must be `1` (defaults to `1` when omitted).
- `adapters` is an optional list of adapter IDs. When omitted it defaults to `["python", "node"]`.
  Only listed adapters are planned. `[]` disables auto-detection.
- `commands` is an optional list of custom steps appended after adapter steps. Names must be
  unique across the whole plan. `run` is a non-empty argv array (no shell). `cwd` is optional,
  relative to the project root, and may not escape it. `timeout_seconds` is optional and positive.
  `env` is optional with string values. The token `{python}` in any argument expands to the
  project's `.venv` interpreter when present (`<root>/.venv/Scripts/python.exe` on Windows or
  `<root>/.venv/bin/python` on POSIX), otherwise to the interpreter running the gate.
- `options` is an optional mapping of adapter ID to an adapter-specific object passed to `plan`.
- JSON only: comments and trailing commas are not accepted in `verify.json`.

## Adapter module API

Built-in adapters ship next to the gate (`verify_adapters/` in the global `oc-baseline/` install).
Add a project adapter at `<project>/.opencode/oc-baseline/verify_adapters/<adapter_id>.py`
(lowercase, no leading underscore; project adapters override shipped ones with the same ID) and
list its ID in `adapters`.

```python
from pathlib import Path
from typing import Any

ADAPTER_ID = "rust"


def plan(root: Path, options: dict[str, Any]) -> list[dict[str, Any]]:
    """Return step dictionaries for a project rooted at `root`."""
    if not (root / "Cargo.toml").is_file():
        return []
    return [
        {
            "name": "cargo-test",
            "run": ["cargo", "test", "--workspace"],
            "timeout_seconds": 600,  # optional
            "cwd": ".",              # optional, relative to project root
            "env": {},               # optional string map
        }
    ]
```

Contract:

- The module must define `ADAPTER_ID` matching its filename stem and a callable `plan(root, options)`.
- `plan` must be deterministic, fast, and read-only. It should detect project markers and return
  an empty list when the stack is not present. It must not install tools, run project code, or
  write files.
- Every returned step must include a unique `name` (within the plan) and a non-empty `run` list of
  non-empty strings. Optional keys are `cwd`, `timeout_seconds`, and `env` as above. Step dicts are
  validated by the core; invalid steps produce a configuration error (exit `2`).
- Adapter steps run with `adapter` set to the adapter ID in the JSON report. Custom commands from
  `verify.json` run with `adapter` set to `"custom"`.
- Keep each step executable non-interactively. Do not use a shell; arguments are passed directly.
- Use the `{python}` placeholder for Python invocations so the core can resolve the project's
  `.venv` interpreter consistently.
- The repository's `tests/` includes a fixture that copies the tool, adds a sample adapter, and
  verifies the loader and step validation.

## Execution semantics

- Steps run sequentially from the project root (or their `cwd`) with the parent environment plus
  step `env`. Captured stdout and stderr are UTF-8 with replacement for invalid bytes. No shell is
  involved; shell operators must be represented by invoking the right program.
- Execution stops at the first step that is not `passed` by default. With `--keep-going`, the core
  runs all remaining steps and reports every result; the run still exits `1` if any step failed,
  errored, or timed out. The JSON `status` is `passed`, `failed`, `no_steps`, or `config_error`.
- Step statuses: `passed` (exit 0), `failed` (non-zero exit), `error` (executable missing, launch
  failure, or invalid environment), `timed_out` (per-step timeout expired).
- Default per-step timeout is 300 seconds; `--timeout SECONDS` overrides all step timeouts for that
  run. The launched process is terminated on timeout; grandchildren it spawned may outlive it
  (especially wrapper scripts such as `npm.cmd`), so avoid watch-mode commands in the plan.
- Human-readable output is written to stdout; with `--json`, stdout contains only the JSON report.
  Diagnostics for configuration errors go to stderr and exit `2`; in `--json` mode a JSON document
  with `status: "config_error"` is still emitted where possible.

## JSON report shape

```json
{
  "schema_version": 1,
  "root": "/abs/path/to/project",
  "status": "passed",
  "ok": true,
  "summary": { "total": 2, "passed": 2, "failed": 0, "errors": 0, "timed_out": 0 },
  "steps": [
    {
      "name": "python-syntax",
      "adapter": "python",
      "command": ["python", "-c", "..."],
      "cwd": "/abs/path/to/project",
      "status": "passed",
      "exit_code": 0,
      "duration_ms": 42,
      "stdout": "syntax ok: 3 files\n",
      "stderr": ""
    }
  ]
}
```

Stdout/stderr captured in JSON are capped to their last 20,000 characters with a leading
truncation marker when longer.
