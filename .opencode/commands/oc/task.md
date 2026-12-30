---
description: Run the full orchestrator workflow (delegate, implement, verify, review) for a task
agent: oc-orchestrator
---

Load the `oc-orchestration` skill and run its workflow for this task:

$ARGUMENTS

If the task above is empty, ask the user what they want to accomplish and stop.

Right-size the process: use reconnaissance and planning only where they add value, delegate all
edits to `oc-implementer`, require deterministic verification from `oc-verifier`, and use
`oc-reviewer` for non-trivial or risky changes. Finish with the evidence-backed final report
defined by the skill. Do not edit files yourself.
