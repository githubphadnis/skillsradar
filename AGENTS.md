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

- **Stack and versions:** Python 3.13 standard library only; static site in plain HTML/CSS/JS
  (no build step, no framework, no runtime dependencies).
- **Build / typecheck / lint / test commands:** `python -m unittest discover -s tests -v`;
  verification gate `python %USERPROFILE%\.config\opencode\oc-baseline\verify.py --json` from the
  repo root.
- **Key directories and architecture boundaries:** `docs/` is the published GitHub Pages site;
  `docs/data/` is generated data served by the page; `tools/radar.py` is vendored from the
  private framework and must not be edited (re-copy per `tools/PROVENANCE.md`);
  `tools/build_site_data.py` turns radar output into site data; `tools/registry.json` is the
  stripped public registry copy; `tests/` holds the unittest suite.
- **Coding conventions and generated files:** never hand-edit `docs/data/radar.json` or
  `docs/data/history/` — regenerate them with `tools/radar.py` +
  `tools/build_site_data.py`; `docs/data/usage.json` comes from `tools/build_usage.py`.
- **Definition of done / extra release checks:** tests and the verification gate pass; the site
  is checked against the real `docs/data/radar.json` (no console errors, filters/search work).
