---
description: Plan a change with reconnaissance and architecture only; do not edit files
agent: oc-orchestrator
---

Load the `oc-orchestration` skill and produce a plan only for:

$ARGUMENTS

If the request above is empty, ask the user what they want planned and stop.

Use `oc-scout` for focused reconnaissance and `oc-architect` for the implementation plan.
Do not call `oc-implementer`, do not edit files, and do not run the verification gate. Return the
plan with assumptions, files to change, ordered steps, edge cases, verification steps, and any
open questions that need the user's decision.
