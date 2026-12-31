# Brief templates

Subagents start with fresh context. Replace every angle-bracket placeholder. Keep briefs short
but self-contained: paths, observed facts, and exact output requirements matter more than prose.

## Common footer for every brief

```
Do not ask the user questions. If something is ambiguous or blocked, return it as a blocker
with the evidence and what you checked. Follow the project's .opencode/oc-baseline/instructions.md
and any AGENTS.md guidance. Do not run git reset --hard, git clean, or read/edit .env secrets;
do not push unless the brief or a standing repo rule asks.
```

## Scout brief

```
Role: oc-scout (read-only reconnaissance)

Objective: Answer the questions below about <area of the codebase> so the orchestrator can plan
<change> without scanning the repository itself.

Questions:
1. Where is <symbol/behavior> implemented and what calls it?
2. What conventions/tests/configuration govern changes here?
3. What existing checks or scripts cover this area?

Hints / starting points (optional): <paths from user or prior findings>

Scope: read-only exploration of the project. Do not review or critique broadly.

Report:
- Findings per question with absolute path:line-range and a one-sentence explanation.
- Key files (why each matters).
- Relevant tests/scripts and how they are invoked.
- Gaps/unknowns (what you searched and did not find).

<common footer>
```

## Architect brief

```
Role: oc-architect (read-only planning)

Objective: Produce an implementation plan for <goal>.

Context and constraints:
- <requirements, acceptance criteria, non-goals>
- <compatibility, performance, security, migration constraints>
- Scout findings: <condensed findings with paths and line ranges>

Open questions already resolved / assumptions allowed:
- <decisions from the user; or "state explicit assumptions in the plan">

Deliverable:
- Understanding and assumptions.
- Approach (note deliberate deviations from existing patterns).
- Change list: files/modules to create or modify and the interfaces/types/schemas affected.
- Ordered implementation steps small enough for a single implementer pass.
- Edge cases and failure modes.
- Verification plan: existing checks plus new/updated tests, with commands where known.
- Risks, open questions, blockers requiring orchestrator/user action.

Do not edit files or run shell commands. Inspect only the files you need.

<common footer>
```

## Implementer brief

```
Role: oc-implementer (implementation and targeted checks)

Objective: <one coherent change>.

Context:
- Relevant files/symbols: <paths and line ranges; summary of what they do>
- Conventions to follow: <patterns, helpers, typing, error handling>
- Plan: <ordered steps, or "use your judgment; this is a small change">
- Prior attempt (for repairs): <what changed and why it failed; include exact failure evidence>

In scope: <files/modules or behavior>
Out of scope: <things not to change>
Constraints: <compatibility, no new dependencies unless unavoidable, do not weaken checks>

Acceptance criteria:
- <observable, testable conditions>

Checks to run before reporting:
- <targeted test/lint/typecheck commands, if known>
- For UI/web/static/data-driven changes: rendered check in a real browser/preview against current
  data (screenshot/DOM/console), after any workflow refresh; report the exact gap if impossible.
- The full verification gate is run by oc-verifier; do not claim it passed.

Report:
- Summary of changes with file paths.
- Tests added/updated and what they cover.
- Exact checks run and outcomes; blocked commands with reason.
- Rendered-UI evidence or the exact gap (for UI changes).
- Deviations, concerns, residual risks, blockers.

<common footer>
```

## Verifier brief

```
Role: oc-verifier (read-only verification)

Objective: Verify <change summary> in the current working tree.

Run:
1. From the project root: python ~/.config/opencode/oc-baseline/verify.py --json
   (Windows cmd: python %USERPROFILE%/.config/opencode/oc-baseline/verify.py --json;
   prefer a project-local .venv interpreter when present; fall back to py -3 or python3
   only if python is unavailable; report which interpreter you used)
   Add --keep-going when <collect all static and test failures in one pass: yes/no>.
2. Additional targeted checks (optional): <commands, if any>
3. Rendered UI (only if the change touches UI/web/static/data-driven pages): real browser/preview
   against current data (in-app browser or screenshot tools; ce-test-browser when installed) with
   DOM, console-error, and screenshot evidence; re-check after any automated data refresh; report
   UNVERIFIED (rendered UI: <why>) if unavailable.

Do not edit files or configuration. If a command is blocked or times out, report it as
BLOCKED/ERROR. Report:
- Verdict: PASS / FAIL / NOT VERIFIED / BLOCKED
- Interpreter, gate command, exit code, per-step status and duration
- For each failure: step, command, exit code, and the smallest useful error excerpt with
  file:line references
- Additional check commands and outcomes
- Rendered-UI evidence or UNVERIFIED (rendered UI: <why>)
- Notes: timeouts, missing tools, skipped checks

<common footer>
```

## Reviewer brief

```
Role: oc-reviewer (independent adversarial review)

Objective: Review the current change for <goal>.

Acceptance criteria:
- <list>

Changed files / diff scope: <paths or "working tree changes; inspect git diff">
Verification evidence from oc-verifier: <verdict, gate exit code, failed/passed steps; or
"not run">

What to check: correctness against acceptance criteria, edge cases, security, data integrity,
concurrency, compatibility, error handling, test adequacy, scope creep, and regressions in nearby
code. Start with git status and read newly created untracked files directly (git diff omits them),
then use the git commands you have and targeted reads; confirm findings against the code.

Report:
- Verdict: APPROVE / APPROVE WITH FINDINGS / CHANGES REQUESTED / BLOCKED
- Findings ordered by severity (Blocker, High, Medium, Low), each with category, path:line,
  what is wrong, why it matters, and a concrete fix or test.
- Open questions (genuine ambiguities only).
- Coverage notes (what you reviewed, what you could not verify).

Do not edit files. Do not manufacture findings; if there are no material issues, say so.

<common footer>
```

## Repair brief

```
Role: oc-implementer (root-cause repair)

Objective: Fix the verified failures below without widening scope unnecessarily.

The previous attempt changed: <files and summary, if known>.
Failure evidence (from oc-verifier):
- Step: <name>
- Command: <command>
- Exit code: <code>
- Error excerpt:
  <key lines with file:line>
  (repeat these four bullets for each failed step when --keep-going collected several)

Investigate the root cause first, explain it briefly, fix it, and rerun the targeted checks that
failed plus any directly affected tests. If the failure is environmental or the required fix is
outside your scope, return a blocker instead of changing unrelated code. Re-run verification is
handled by oc-verifier; do not claim the full gate passed unless you actually ran it.

Report: root cause, files changed, checks run with outcomes, remaining concerns.

<common footer>
```
