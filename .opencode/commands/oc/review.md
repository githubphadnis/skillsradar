---
description: Review current changes with the independent read-only reviewer
agent: oc-reviewer
subagent: true
---

Load the `oc-review` skill and review the current working tree changes.

Task and acceptance criteria (if omitted, infer the goal from the diff and state your inference):

$ARGUMENTS

Use the git commands available to you and targeted code reads. Confirm every finding against the
current code, cite `path:line`, and report findings ordered by severity with a concrete fix or
test. If verification evidence is not provided, note that you could not confirm the gate ran. Do
not edit files.
