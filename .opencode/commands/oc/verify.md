---
description: Run the deterministic verification gate and report evidence
agent: oc-verifier
subagent: true
---

Load the `oc-verification` skill and verify the current working tree.

Run the deterministic gate from the project root:

`python ~/.config/opencode/oc-baseline/verify.py --json`

On Windows cmd.exe use `python %USERPROFILE%/.config/opencode/oc-baseline/verify.py --json`.
Pass `--root PATH` to verify a different project root.

If `python` is unavailable, use `py -3` or `python3` and report which interpreter you used.
Do not edit files or configuration. Report the verdict, interpreter, gate exit code, per-step
status, and failure excerpts with file and line references. Treat timeouts, missing tools, blocked
commands, and a zero-step run as not verified. Additional focus from the user, if any:

$ARGUMENTS
