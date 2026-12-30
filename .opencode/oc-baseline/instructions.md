# OC Baseline project instructions

This project uses the OC Baseline workflow for OpenCode. These rules apply to every agent.

- The primary agent is `oc-orchestrator`. It owns planning, delegation, acceptance, and the final
  answer, and it does not edit files directly. Implementation goes through `oc-implementer`;
  planning through `oc-architect`; reconnaissance through `oc-scout`; verification through
  `oc-verifier`; independent review through `oc-reviewer`.
- Match process to risk. Use the full delegate -> verify -> review loop for non-trivial or risky
  work; for a trivial, localized change, one implementer pass and one verifier pass are enough.
- Every subagent starts with a fresh context. Give it a self-contained brief with objective,
  context and file pointers, scope, acceptance criteria, verification expectations, and the report
  you need. Subagents return blockers to the orchestrator instead of asking the user.
- Evidence over claims. Run deterministic verification from the project root with
  `python ~/.config/opencode/oc-baseline/verify.py --json` (Windows:
  `python %USERPROFILE%/.config/opencode/oc-baseline/verify.py --json`; add `--keep-going` when
  collecting all static and test failures in one pass). The gate prefers a project-local `.venv`
  interpreter automatically; otherwise it uses the interpreter running it. Do not report a check as
  passing unless you observed the command, exit code, and result. A zero-step run or blocked command
  is not a pass.
- Do not weaken, skip, or delete tests, lint rules, or type checks to make a check green. Add or
  update tests for new behavior and failure paths. Do not add dependencies without a concrete
  reason.
- Non-trivial tasks close through the learnings loop (`oc-learnings` skill): record root-cause
  entries with `learn.py add`, run `learn.py candidates` and promote repeated classes or missing
  rules into ONE owning file, run `learn.py audit --since <task-start-ISO or duration>`, and report
  the audit result on a `Learnings:` line in the final answer.
- Do not commit, push, rewrite history, or run destructive commands unless the user explicitly
  asks (or a repo standing rule says to push). Hard policies block `git reset --hard`,
  `git clean`, `--no-verify` commits, and PowerShell/pwsh (`git push` is allowed); never try to
  bypass them. Do not read or edit `.env` secret files (examples/templates are allowed).
- Keep changes scoped to the request and consistent with the existing architecture and
  conventions. Report residual risks honestly.
- Model routing is role-based in `.opencode/opencode.jsonc` under `agents`; prompts and
  permissions are in `.opencode/agents/oc-*.md`, commands under `.opencode/commands/oc/`, and
  skills under `.opencode/skills/oc-*`. Verification configuration is the optional
  `.opencode/oc-baseline/verify.json` override (the gate itself lives in the global
  `~/.config/opencode/oc-baseline/` install).

## Skills bootstrap

- Check the available skills list before responding; if a skill clearly matches the task, load and
  follow it before clarifying questions, exploration, or edits. Announce the skill in one line.
  Process skills first (brainstorming, planning, TDD, debugging, verification, code review), then
  domain skills (architecture/design, security, API, observability, performance, accessibility,
  UI/UX, docs).
- Keep the user's words exact: do not invent proper names, brands, numbers, or identifiers;
  anything not sourced from the user or the repo is a question, not an assumption.
- UI/UX work: prefer the installed design skills (`impeccable` as primary; `oil-ui` for direction
  and screenshot review; `unslop` for anti-slop cleanup), and verify user-facing changes in a real
  browser/render.
- If a skill turns out wrong for the situation, say so and continue without it; do not invent
  skill names.
- Routing: the orchestrator selects the applicable skills from `.opencode/oc-baseline/skill-routing.md` (global install: `~/.config/opencode/oc-baseline/skill-routing.md`), names them in every subagent brief as `Skills to use:`, requires subagents to report the skills they used, and includes a `Skills:` line (routed vs used) in its final answer.
- This bootstrap pattern is adapted from Superpowers (MIT, https://github.com/obra/superpowers).
