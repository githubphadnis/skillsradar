---
name: OC Baseline Learnings
description: Use when starting, debugging, or closing any task to consult prior error and infra lessons, record new learnings from what broke or surprised, and promote repeated failure classes into one owning rule. Maintains the durable learnings ledger and digest.
---

# OC Baseline Learnings

A durable, local ledger of what broke, why, and the rule that prevents a repeat. It pairs a raw
capture ledger (`ledger.jsonl`) with a curated digest (`LEARNINGS.md`) and follows a
self-learning loop: consult, record, promote, audit, digest.

## When it fires

- **Task start:** before planning or debugging in an area, read the curated digest (`LEARNINGS.md`)
  and search the ledger (`list --query`/`--area`) for that area; do not wait for close-out.
- **Immediately after any failure, blocker, or surprise:** record the root cause right away (failed
  gate step, wrong assumption, infra quirk, operator fix, permissions, network, containers,
  storage, CI) instead of deferring it to session close.
- **Session close:** record anything still missing, promote repeated classes or missing rules,
  then run the audit so the next session starts smarter.

## Consult

- Curated digest: `LEARNINGS.md` in the ledger directory (see Storage below).
- Cross-project curated notes live in the OC Baseline source repository under `docs/`
  (`ERRORS_AND_INFRA_LEARNINGS.md`, with context in `MIGRATION_LEARNINGS.md` and
  `SKILL_RADAR.md`); locate that checkout or rely on the local digest.
- Search raw captures with `list --query <text>`, `list --area <area>`, or `list --open`.
- Capture and promotion rules live in `references/ledger-format.md` and
  `references/promotion-rules.md`.

## Record

Immediately after a fix or blocker, add one entry per root cause. Redact secrets: name the
environment variable or file path, never the value.

Windows cmd (project install; use `%USERPROFILE%\.config\opencode\skills\oc-learnings\scripts\learn.py`
for a global install):

```bat
python .opencode\skills\oc-learnings\scripts\learn.py add --area verify --class "pytest not detected" --symptom "nested tests ignored by the python adapter" --cause "adapter only checks the root tests dir" --fix "added a custom pytest command to verify.json" --rule "configure verify.json commands for nested test trees" --status fixed --source "docs/VERIFICATION.md:42"
```

POSIX uses `/` separators: `python .opencode/skills/oc-learnings/scripts/learn.py add ...`.

- Required: `--area`, `--class`, `--symptom`, `--cause`, `--fix`. Optional: `--rule` (empty marks
  a missing rule for promotion), `--status` (`fixed` default, `open`, `caveat`), `--source`
  (`path:line` or URL), `--project` (defaults to the current directory name), `--dir`.
- One root cause per entry; keep `--class` short and reusable (it is what `candidates` counts).
- An existing entry for the same area, class, and normalized symptom is reported as
  `duplicate <id>` and not appended again.

## Promote (self-learning)

1. Run `python .opencode\skills\oc-learnings\scripts\learn.py candidates`.
2. A `class` appearing two or more times, or an entry with an empty `rule`, is a candidate.
3. Edit exactly ONE owning file with a replacement rule (replace or merge stale lines; never
   append a duplicate). Pick the owner from `references/promotion-rules.md`.
4. Mark it promoted:
   `python .opencode\skills\oc-learnings\scripts\learn.py promote <id> --to <owner-path>`.
5. Never fan one lesson out into several docs, and never weaken tests, checks, or policies to go
   green. If the rule belongs in the baseline template, change `template/` in the OC Baseline
   repository and update its contract tests.

## Audit (close-out check)

Before reporting a non-trivial task, run the close-out audit so the learning loop is checkable:

```bat
python .opencode\skills\oc-learnings\scripts\learn.py audit --since <YYYY-MM-DD|ISO|Nm|Nh|Nd|today> [--json] [--fail-if-none]
```

- `--since` accepts an ISO date (`YYYY-MM-DD` = UTC midnight), an ISO timestamp
  (`YYYY-MM-DDTHH:MM:SSZ` or another parseable space/offset form), a relative duration
  (`30m`, `2h`, `7d`), or `today` (UTC midnight).
- It reports the ledger path, total entries, entries since the cutoff, open/caveat and promoted
  counts, and promotion candidates (repeated unpromoted classes and entries with an empty rule).
- `--json` emits the machine-readable shape documented in `references/ledger-format.md`.
- Exit codes: `0` normal; `1` only when `--fail-if-none` is set with `--since` and zero entries
  were recorded since the cutoff (a warning is printed to stderr); `2` on invalid arguments such
  as an unparseable `--since` (`error: ...` on stderr).
- The audit only checks what is in the ledger; it is not a substitute for recording real entries
  for failures and surprises during the task.

## Digest and storage

- `digest` regenerates `<ledger-dir>/LEARNINGS.md`; `add` and `promote` also refresh it. The
  digest is deterministic (no timestamp), grouped by area then class.
- Default ledger directory: `~/.config/opencode/oc-learnings/` (`ledger.jsonl` +
  `LEARNINGS.md`). Override with the `OC_LEARNINGS_DIR` environment variable or `--dir PATH`.
- The ledger is local runtime state, not an installer-managed file: reinstalling or removing the
  baseline never touches it.
- Useful forms: `learn.py list --open`, `learn.py list --query timeout`,
  `learn.py candidates --dir <path>`, `learn.py audit --since 2h --json`,
  `learn.py audit --since today --fail-if-none`, `learn.py digest --dir <path>`.
- One writer at a time is assumed (Windows); do not point parallel writers at one ledger dir.

## Repo pairing

- The skill installs with the baseline into projects (`.opencode/skills/oc-learnings/`) and
  global configs (`~/.config/opencode/skills/oc-learnings/`); `scripts/learn.py` and
  `references/` ship next to `SKILL.md`.
- Project-specific captures stay in the local ledger; curated cross-project docs stay in the
  OC Baseline source repository under `docs/` so the template and its tests remain the source
  of truth.
