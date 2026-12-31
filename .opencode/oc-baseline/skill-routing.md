# Skill routing

The orchestrator reads this table at task start, picks the smallest set of skills that apply, and names them in every subagent brief as a `Skills to use:` line. Subagents load those skills (or follow guidance quoted in the brief when they cannot load skills themselves) and list the skills they actually used in their report. The reviewer checks that routed skills were used, or that a skip is explained.

## Process (per stage, always considered)
- Design/creative work before coding: `brainstorming`
- Implementation plan before coding: `writing-plans`
- Tests before implementation: TDD (`test-driven-development`)
- Any bug, failing test or unexpected behaviour: `systematic-debugging` before proposing fixes
- Before claiming done or passing: `verification-before-completion`, then the deterministic gate; rendered-UI sign-off is mandatory for UI/web/static/data-driven changes (real browser/preview or screenshot tools; `ce-test-browser` when installed) and refreshed data is re-verified after automated workflows/CI/deploys
- Completing a task or branch, before review/merge: `requesting-code-review` / `receiving-code-review`
- Finishing/merging a branch: `finishing-a-development-branch`; parallel independent work: `dispatching-parallel-agents`; isolated workspace: `using-git-worktrees`
- Simplify after implementation: `ce-simplify-code`
- Handoff: `ce-handoff` create flow/format from verified state (read-only git HEAD/branch/clean, file, config checks first; on resume check drift before acting); plain explanation of a decision or change: `ce-explain`; de-slop prose: `ce-noslop`
- Choosing between ideas: `ce-bakeoff`; generate options: `ce-ideate`
- Writing or editing a skill: `writing-skills`

## Domain (by task type)
- User-facing UI (page, component, layout, form, styles, copy): `impeccable` (primary), `oil-ui` for direction/screenshot review, `unslop` for cleanup, `frontend-ui-engineering`, `accessibility-engineering`; rendered verification in a real browser/preview against real current data is mandatory for sign-off (`ce-test-browser` when the agent-browser CLI is installed; otherwise the in-app browser or screenshot tools); static tests alone are not UI proof, and refreshed data is checked after automated workflows
- New or changed API, module boundary or data contract: `api-and-interface-design`; record the design decision: `documentation-and-adrs`
- Deprecating, migrating, schema changes, expand/contract: `deprecation-and-migration`
- Untrusted input, auth, sessions, secrets, payments, third-party services: `security-and-hardening` (a full audit can use the optional candidate cloudflare-security-audit once adopted — not installed yet)
- New production-facing behaviour, or diagnosing production issues: `observability-and-instrumentation`
- Shipping to production / release checklist: `shipping-and-launch`; CI, build or deployment pipelines: `ci-cd-and-automation`
- Performance work: `performance-optimization`
- Module structure, codebase architecture, domain vocabulary: `codebase-design`, `improve-codebase-architecture` (manual-only), `domain-modeling`
- Planning document review: `ce-plan`

## Rules
- Route the smallest set that actually applies; do not list skills that do not fit.
- A routed skill that is skipped needs a one-line reason in the subagent or reviewer report.
- If a subagent cannot load skills itself, the orchestrator reads the skill's `SKILL.md` and quotes its governing steps into the brief (still name the skill in `Skills to use:`).
- At close, record the skills actually used in the scorecard (one entry per target) and note routed-but-unused skills. A skill that is repeatedly routed but never used is a retirement candidate.
- Keep this table in sync with the registry when skills are adopted or retired.
