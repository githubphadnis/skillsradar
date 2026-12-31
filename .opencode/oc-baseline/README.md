# OC Baseline (installed in this project)

This directory is managed by the OC Baseline installer. OpenCode **V2** is required: native V2
config keys are rejected by legacy 1.x CLIs (for example 1.17.9). Check `opencode --version` before
using these files and upgrade if it reports 1.x.

For a project install, configuration and tooling live under `.opencode/`:

| Path | Purpose |
| --- | --- |
| `.opencode/opencode.jsonc` | Native OpenCode V2 config: default agent, role-based model routing, safe permissions/policies, compaction, tool output. |
| `.opencode/agents/oc-*.md` | Prompts, modes, steps, and least-privilege permissions for the six roles. |
| `.opencode/commands/oc/*.md` | `/oc/task`, `/oc/plan`, `/oc/verify`, `/oc/review` commands. |
| `.opencode/skills/oc-*` | Orchestration brief templates, verification contract, review checklist, and the `oc-learnings` ledger skill (`scripts/learn.py`; ledger data lives in `~/.config/opencode/oc-learnings/`). |
| `.opencode/oc-baseline/instructions.md` | Persistent guidance loaded by OpenCode via `instructions`. |
| `.opencode/oc-baseline/verify.json` | Verification gate config: adapters and custom commands. |
| `.opencode/oc-baseline/verify_adapters/` | Optional project adapters (merged with the shipped adapters; project wins on duplicate IDs). |
| `.opencode/oc-baseline/verify.py` + `verify_adapters/` | Legacy project-local gate copy; the gate is normally installed globally (see "Gate location and root"). |
| `.opencode/oc-baseline/routing.json` | Active profile and role-to-model mapping for reference. |
| `.opencode/oc-baseline/manifest.json` | Installed baseline version, profile, and file hashes. |

A `--global` install uses the same files mapped directly into the OpenCode global config
directory (`agents/`, `commands/`, `skills/`, `oc-baseline/`, and `opencode.jsonc`) instead of
under `.opencode/`.

If this was a new project, a root `AGENTS.md` was also created. In an existing project an
existing `AGENTS.md` is never overwritten; the baseline guidance still loads from
`.opencode/oc-baseline/instructions.md`.

## Gate location and root

The deterministic gate is installed globally: `~/.config/opencode/oc-baseline/verify.py` (Windows:
`%USERPROFILE%/.config/opencode/oc-baseline/verify.py`). Run it from the project root; the default
project root is the current working directory, and `--root PATH` overrides it. A project needs no
`.opencode` framework copy: an optional per-project `verify.json` at
`<project>/.opencode/oc-baseline/verify.json` overrides the shipped defaults, and optional custom
adapters at `<project>/.opencode/oc-baseline/verify_adapters/` extend the shipped adapters.

## Daily use

- OpenCode defaults to the `oc-orchestrator` primary agent.
- `/oc/task <goal>` runs the full delegate -> implement -> verify -> review loop.
- `/oc/plan <goal>` plans without editing.
- `/oc/verify [focus]` runs the deterministic gate in a background verifier subagent.
- `/oc/review [context]` runs the independent read-only reviewer in a background subagent. The
  reviewer starts with `git status` and reads new untracked files, because `git diff` omits them.
- For unattended runs (`opencode run --auto`), hard policies still block `git reset --hard`,
  `git clean`, `--no-verify` commits, PowerShell/pwsh, and reading or editing `.env` secrets.
  `git push` is allowed, but push only when asked or when a standing repo rule says so.

## Verification gate

Run from the project root with the interpreter that has the project's tools installed:

```
python ~/.config/opencode/oc-baseline/verify.py --json
python ~/.config/opencode/oc-baseline/verify.py --json --keep-going
python ~/.config/opencode/oc-baseline/verify.py --list
```

On Windows cmd.exe, use `python %USERPROFILE%/.config/opencode/oc-baseline/verify.py --json`
(forward slashes work in Python on Windows). A legacy project-local install still works from
`.opencode/oc-baseline/verify.py`.

- Exit `0`: every planned step passed. Exit `1`: a step failed, errored, or timed out. Exit `2`:
  configuration error, or no steps detected (not verified - never treat as a pass).
- `--keep-going` continues after a failure and reports all failures in one pass; the exit code is
  still `1` if anything did not pass. Without it, the gate stops at the first non-passed step.
- Interpreter: `{python}` and built-in Python-adapter steps prefer a project-local `.venv`
  interpreter (`.venv/Scripts/python.exe` on Windows, `.venv/bin/python` on POSIX) when present;
  otherwise they use the interpreter running the gate. `--list` shows the resolved path.
- Python adapter: compile check plus pytest/Ruff/mypy/Pyright when their config/tests are
  detected. Node adapter: package-manager scripts `typecheck`/`type-check`, `lint`, `test`,
  `build`, or local `tsc --noEmit` when no scripts match.
- Add commands for any stack, or disable an adapter, in the project's optional
  `.opencode/oc-baseline/verify.json`.
- Add another stack adapter as `<project>/.opencode/oc-baseline/verify_adapters/<id>.py` (shipped
  adapters live next to the gate); see
  `.opencode/skills/oc-verification/references/adapter-contract.md`.
- The gate is not UI verification. UI/web/static/data-driven changes need a rendered browser or
  preview check against current data (DOM/screenshot/console evidence), re-checked after any
  automated workflow refresh; if it cannot be rendered, report `UNVERIFIED (rendered UI: <why>)`.

Example `verify.json` with a custom command:

```json
{
  "schema_version": 1,
  "adapters": ["python", "node"],
  "commands": [
    { "name": "go-test", "run": ["go", "test", "./..."] }
  ],
  "options": {}
}
```

## Remapping model roles

The six role slots are `orchestrator`, `architect`, `scout`, `implementer`, `verifier`, and
`reviewer`. The default `opencode-go` profile routes `oc-reviewer` to a non-DeepSeek model
(`opencode-go/gpt-6-luna`) for cross-family review; `opencode-go/claude-haiku-5-5` is another
cross-family option, and `opencode-go/deepseek-v4-pro#high` is a same-family fallback. The
`deepseek-api` and `free` profiles are DeepSeek-only.

Edit the `agents.<id>.model` values in `.opencode/opencode.jsonc` directly, or rerun the
installer from the OC Baseline repository so it re-renders and records the mapping:

```
python <path-to-oc_baseline_setup>/install.py --target <this-project> --force --set-role reviewer=opencode-go/claude-haiku-5-5
```

Reinstalling with a different profile or roles replaces `.opencode/opencode.jsonc` and
`.opencode/oc-baseline/routing.json`; the installer backs them up under
`.opencode/oc-baseline/backups/<timestamp>/` first. If you customize other managed files and
reinstall, differing files are reported as conflicts unless `--force` is used, so keep project
specific changes in a root `opencode.jsonc` or your own agents, commands, and skills whenever
possible.

Precedence note (OpenCode V2): `.opencode/opencode.jsonc` takes precedence over a project-root
`opencode.jsonc` for general settings, **except `policies`**. Project-root and global policies
outrank `.opencode/opencode.jsonc`, so a subdirectory config cannot loosen them. Put
organization-wide or root-level security policies in the root/global/managed configuration and
review root policy changes as security-relevant.

## Updating and removing

- Re-run the installer against this project's path. Unchanged files are reported `UNCHANGED`;
  edited managed files conflict unless `--force` is passed (which backs them up first).
- Backups live under `.opencode/oc-baseline/backups/`; exclude that directory from commits if you
  keep backups around.
- To remove the baseline, delete `.opencode/opencode.jsonc`, `.opencode/agents/oc-*.md`,
  `.opencode/commands/oc/`, `.opencode/skills/oc-*`, and `.opencode/oc-baseline/`, then remove the
  baseline section from any `AGENTS.md` you want to clean up.
