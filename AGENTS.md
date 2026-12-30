# Project instructions

<!--
  This file was created by the OC Baseline installer because the project had no AGENTS.md.
  Add project-specific build, test, architecture, and convention notes below. The baseline's
  own workflow guidance is loaded from .opencode/oc-baseline/instructions.md so it stays
  updatable without rewriting this file.
-->

## Quick start for agents

- Use the `oc-orchestrator` primary agent (default) and the `/oc/task`, `/oc/plan`,
  `/oc/verify`, and `/oc/review` commands.
- Deterministic verification gate: `python ~/.config/opencode/oc-baseline/verify.py --json` (on
  Windows `python %USERPROFILE%/.config/opencode/oc-baseline/verify.py --json`), run from the
  project root. Add stack-specific commands or adapters in the optional
  `.opencode/oc-baseline/verify.json`.
- Model routing slots live under `agents` in `.opencode/opencode.jsonc`. Prompts and permissions
  live in `.opencode/agents/oc-*.md`; skills in `.opencode/skills/oc-*`.
- Learnings close-out: record root-cause entries with
  `python .opencode/skills/oc-learnings/scripts/learn.py add ...`, promote repeated classes or
  missing rules into ONE owning file, then run
  `python .opencode/skills/oc-learnings/scripts/learn.py audit --since <task-start-ISO or duration>`
  and include the result on a `Learnings:` line in the final report.

## Project-specific notes

<!-- Fill these in as the project takes shape. Keep them short and actionable. -->

- **Stack and versions:**
- **Build / typecheck / lint / test commands:**
- **Key directories and architecture boundaries:**
- **Coding conventions and generated files:**
- **Definition of done / extra release checks:**
