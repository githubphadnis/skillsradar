---
name: OC Baseline Verification
description: Use when running or interpreting the OC Baseline deterministic verification gate (~/.config/opencode/oc-baseline/verify.py; Windows %USERPROFILE%/.config/opencode/oc-baseline/verify.py), reporting its evidence, adding project-specific commands in verify.json, or adding a verification adapter for another language stack.
---

# OC Baseline Verification

The verification gate is a deterministic, local, standard-library Python runner installed globally
at `~/.config/opencode/oc-baseline/verify.py` (Windows:
`%USERPROFILE%/.config/opencode/oc-baseline/verify.py`). It plans commands from auto-detected stack
adapters plus explicit project commands, runs them from the project root without a shell, and
reports exact exit codes and outputs. It never installs dependencies and never edits project code.

## Gate location and root

- Run the gate from the project root; the default project root is the current working directory.
  `--root PATH` overrides it.
- A project needs no `.opencode` framework copy. An optional per-project `verify.json` at
  `<project>/.opencode/oc-baseline/verify.json` overrides the shipped defaults, and optional custom
  adapters at `<project>/.opencode/oc-baseline/verify_adapters/` extend the shipped adapters.
- A legacy project-local install still works at `.opencode/oc-baseline/verify.py`.

## Run it

From the project root, preferring a project-local `.venv` interpreter when present
(`.venv/Scripts/python.exe` on Windows or `.venv/bin/python` on POSIX), otherwise `python`,
`py -3`, or `python3`:

```
python ~/.config/opencode/oc-baseline/verify.py --json
python ~/.config/opencode/oc-baseline/verify.py --json --keep-going
```

On Windows cmd.exe use `python %USERPROFILE%/.config/opencode/oc-baseline/verify.py --json`
(forward slashes work in Python on Windows).

The gate automatically uses `<root>/.venv` for `{python}` placeholders and the built-in Python
adapter when that interpreter exists, even if you launch the gate with a global Python. Report
which interpreter you actually used. Useful flags:

- `--list` - show planned steps (including the resolved interpreter path) without running them.
- `--json` - emit one machine-readable JSON document (no extra human text on stdout).
- `--keep-going` - continue running remaining steps after a failure and report every result. Use it
  when the orchestrator asks for all lint, typecheck, and test failures in one pass; the exit code
  is still `1` if any step did not pass.
- `--root PATH` - verify a different project root (defaults to the current working directory).
- `--timeout SECONDS` - override the per-step timeout for every step (default 300 seconds).
- `--step NAME` - run only the named step (repeatable).

Exit codes:

| Code | Meaning |
| --- | --- |
| `0` | One or more steps ran and all passed. |
| `1` | At least one step failed or errored/timed out. Without `--keep-going`, execution stopped at the first non-passed step. |
| `2` | Usage/configuration error, or no verification steps were detected (NOT VERIFIED). |

A zero-step run is never a pass. Do not claim verification passed if the gate exited `2` with no
steps; report that verification is not configured and point to `verify.json`.

## Default adapters

- **python** - activates when the project has Python markers (`pyproject.toml`,
  `requirements*.txt`, `setup.py`, `setup.cfg`, `tox.ini`, `pytest.ini`, `.python-version`, or
  root `*.py`). Runs a syntax check over project `.py` files (excluding virtualenvs, caches, and
  generated directories), then adds `{python} -m pytest -q` when tests/pytest configuration are
  detected, `{python} -m ruff check .` for Ruff configuration, `{python} -m mypy .` for mypy
  configuration, and `pyright` for Pyright configuration. `{python}` resolves to the project's
  `.venv` interpreter when present, otherwise to the interpreter running the gate; the gate does
  not create virtual environments or install tools.
- **node** - activates when `package.json` exists at the project root. Uses the package manager
  from `packageManager` or lockfiles (`pnpm`, `yarn`, `bun`, otherwise `npm`) and runs available
  scripts in order: typecheck (`typecheck` / `type-check`), `lint`, `test`, `build`. If no scripts
  exist but `tsconfig.json` and a local `node_modules/typescript/bin/tsc` are present, runs
  `tsc --noEmit` via Node.

## Project commands and other stacks

Edit the project's optional `.opencode/oc-baseline/verify.json` (JSON, comments not supported) to
add commands for any stack or to override auto-detection; without it the gate uses its shipped
defaults. Commands are argv arrays executed without a shell; they must
not rely on shell operators such as `&&` or pipes from the JSON config.

```json
{
  "schema_version": 1,
  "adapters": ["python", "node"],
  "commands": [
    { "name": "go-test", "run": ["go", "test", "./..."], "timeout_seconds": 300 },
    { "name": "custom", "run": ["{python}", "-m", "pytest", "-q"], "cwd": "." }
  ],
  "options": {}
}
```

- `adapters`: adapter IDs to plan. Use `[]` to disable auto-detection and rely only on `commands`.
  Unknown adapter IDs are a configuration error.
- `commands`: optional steps appended after adapter steps. Each needs `name` and non-empty `run`
  (array of strings). Optional: `cwd` (relative to the project root, must stay inside it),
  `timeout_seconds` (positive number), `env` (string map merged into the process environment).
  `{python}` in any argument expands to the project's `.venv` interpreter when present, otherwise
  to the interpreter running the gate.
- `options`: optional per-adapter option object keyed by adapter ID.
- To add a new stack adapter, drop a Python module in the project's
  `.opencode/oc-baseline/verify_adapters/` (shipped adapters live in the gate's own
  `verify_adapters/` directory) and add its ID to `adapters`. See `references/adapter-contract.md`.

## Interpreting results

The JSON report has `ok`, `status` (`passed`, `failed`, `no_steps`, `config_error`), `summary`
(`total`, `passed`, `failed`, `errors`, `timed_out`), and `steps`. Each step has `name`, `adapter`
(or `custom`), `command` (argv list), `cwd`, `status` (`passed`, `failed`, `error`, `timed_out`),
`exit_code`, `duration_ms`, and captured `stdout`/`stderr` (truncated in JSON to the tail when
very long). By default steps stop at the first non-passed step so evidence is focused; with
`--keep-going` every planned step runs and `steps`/`summary` cover all of them. `summary.total`
always counts executed steps, and the human summary reports planned vs executed counts.

When reporting to the orchestrator:

- State the interpreter (and whether it was a project `.venv` interpreter), command, exit code,
  step names, and counts.
- For failures quote the smallest useful error excerpt with `file:line` references; do not hide
  assertion messages, compiler diagnostics, or stack traces.
- Treat timeouts, missing executables (status `error`), blocked permissions, and no-step runs as
  not passed, and say why.
- Never modify the gate, its config, or application code to make a result green; the verifier is
  read-only. If the gate needs a fix, report it to the orchestrator.

## Rendered UI verification

The deterministic gate and static string/CSS tests are not UI verification. When a change touches
user-facing UI, web pages, static sites, or data-driven front ends:

- Render the actual page in a real browser or preview (in-app browser or screenshot tools;
  `ce-test-browser` when installed) against the real, current data, not fixtures alone.
- Inspect the DOM, console errors, and a screenshot; quote that evidence in the report.
- After any automated workflow, CI job, pipeline, or import refreshes data, commits artifacts, or
  deploys, re-run the rendered check against the refreshed state; an unrefreshed preview is not
  proof.
- If no rendered check is possible (no browser/screenshot tool, blocked command, no running app),
  report `UNVERIFIED (rendered UI: <why>)`; never report a pass from static tests alone.
