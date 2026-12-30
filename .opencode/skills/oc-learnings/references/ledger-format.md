# Learnings ledger format

The ledger directory holds two files:

- `ledger.jsonl` - raw captures, one JSON object per line, appended in normal use.
- `LEARNINGS.md` - deterministic digest regenerated from `ledger.jsonl`.

## Entry schema

| Field | Required | Meaning |
| --- | --- | --- |
| `id` | yes | First 8 hex chars of SHA-1 over area, class, and normalized symptom (pipe-joined, UTF-8). |
| `ts` | yes | UTC capture time, `YYYY-MM-DDTHH:MM:SSZ`. |
| `project` | yes | Project name; defaults to the current directory name. |
| `area` | yes | Lowercase area slug (see vocabulary below). |
| `class` | yes | Lowercase reusable failure class; this is what rule-of-two counting groups. |
| `symptom` | yes | What was observed, single line, original wording kept. |
| `cause` | yes | Root cause, not the surface error message. |
| `fix` | yes | What actually resolved it. |
| `rule` | yes | Generalizable rule; empty string means "not yet promoted". |
| `status` | yes | `fixed`, `open`, or `caveat`. |
| `source` | yes | `path:line`, URL, or empty; never a secret value. |
| `promoted_to` | no | Owning file the rule was merged into (set by `promote`). |

## Identity and normalization

- `normalized symptom`: trimmed, lowercased, internal whitespace collapsed to single spaces.
- `area` and `class`: trimmed, lowercased, whitespace collapsed. All text fields are stored
  single-line. A CLI value that is only a matching pair of quotes (`""` or `''`) is treated as an
  empty argument.
- `id = sha1("area|class|normalized symptom").hexdigest()[:8]`. Same area, class, and symptom
  means same id; `add` prints `duplicate <id>` and exits `0` without appending.

## Area vocabulary

| Area | Meaning |
| --- | --- |
| `setup` | Install, bootstrap, upgrade, and repo wiring. |
| `permissions` | Approval prompts, agent permissions, policies, path access. |
| `verify` | Verification gate, adapters, interpreter selection, exit codes. |
| `ci` | GitHub Actions, checks, pipelines, release automation. |
| `docker` | Images, compose, container builds, volumes. |
| `portainer` | Stack deploys and container operations on hosts. |
| `network` | DNS, tunnels, routing, TLS, connectivity between hosts. |
| `cloudflare` | Cloudflare Tunnel, DNS records, Zero Trust access. |
| `storage` | Disks, mounts, shares, NFS/SMB, file permissions. |
| `nas` | Synology/NAS services, datasets, quotas, snapshots. |
| `app` | Application logic, UI, APIs, tests. |
| `process` | Workflow, operator handoffs, agent/process rules. |

Any lowercase slug (`[a-z0-9][a-z0-9-]*`) is accepted; use the table value unless a new area is
clearly needed.

## Status, ordering, and tolerance

- `status`: `fixed` (resolved and verified), `open` (known, unresolved), `caveat` (works with a
  documented limit). `list --open` shows `open` and `caveat`.
- `list` sorts by `ts` then `id`; `--query` is a case-insensitive substring over symptom, cause,
  fix, and rule.
- Digest ordering: entries grouped by `area`, then `class`, then sorted by `ts` and `id`. It
  contains the title, entry count, and per entry symptom, status, id, cause, fix, rule, source,
  and `promoted_to` when present. No timestamp is embedded, so the same ledger renders identical
  bytes.
- Malformed JSONL lines (bad JSON, non-object, missing string `id`) are skipped with a warning on
  stderr; valid lines still load. A missing ledger is treated as empty with a stderr warning for
  `list`, `candidates`, `audit`, and `digest`; `add` creates it. An existing ledger that cannot be
  read (I/O error, or `ledger.jsonl` is a directory) is a hard error: exit `2` with `error: ...`
  on stderr, and no append or digest write happens.
- `candidates` ignores entries whose `promoted_to` is non-empty (they no longer count toward a
  repeated `class` or a missing rule); `list` and `list --open` still show them.
- `promote` rewrites `ledger.jsonl` atomically (temp file + `os.replace`), so malformed lines
  warned about on load are dropped on that rewrite.
- Redaction: never store tokens, passwords, PATs, private keys, `.env` values, or credentialed
  connection strings. Reference the environment variable name or file path instead.
- Concurrency: single-writer assumption (notably on Windows); do not share one ledger directory
  across parallel writers.

## Audit command

`learn.py audit [--since <cutoff>] [--json] [--fail-if-none] [--dir <path>]` summarizes the ledger
for task close-out. It uses the same candidate computation as `candidates` (repeated unpromoted
classes of two or more entries, plus unpromoted entries with an empty `rule`) and excludes
promoted entries from candidates.

Cutoff parsing for `--since` (all converted to UTC):

| Form | Meaning |
| --- | --- |
| `YYYY-MM-DD` | UTC midnight on that date. |
| `YYYY-MM-DDTHH:MM:SSZ` (or parseable space/offset forms) | Explicit timestamp; naive values are treated as UTC. |
| `Nm`, `Nh`, `Nd` | Minutes, hours, or days before now. |
| `today` | UTC midnight of the current day. |
| anything else | Invalid input: exit `2` with `error: ...` on stderr. |

Behavior:

- Entries whose `ts` is missing or unparseable are excluded from the `since` match but still count
  toward `total`; malformed lines are skipped with the same warnings as `list`.
- If `--since` is given and no entries match, a warning
  `warning: no learnings recorded since <ISO>` goes to stderr. Without `--fail-if-none` the command
  still exits `0`; with `--fail-if-none` it exits `1`. `--fail-if-none` has no effect without
  `--since`.
- Human output prints the ledger path, total entries, `since <ISO>` count and matching
  id/area/class/symptom rows, open/caveat count, promoted count, and candidate summary/count.
- `--json` output keys: `ledger` (path), `total`, `since` (ISO UTC or `null`), `since_count`,
  `since_entries` (list of `{id, area, class, symptom, ts}`, ordered by `ts` then `id`),
  `open_count` (status `open` or `caveat`), `promoted_count` (non-empty `promoted_to`),
  `candidates` (`{repeated_classes: [{class, ids}], missing_rule: [ids]}`), `candidate_count`
  (`len(repeated_classes) + len(missing_rule)`), and `warning` (string or `null`).
- Exit codes: `0` normal, `1` `--fail-if-none` with zero entries since the cutoff, `2` invalid
  input or unreadable ledger (`error: ...` on stderr).
