# Skills Radar

Public radar of agent skills worth adopting — ranked daily from GitHub.

Design doc: [docs/superpowers/specs/2026-12-30-skills-radar-design.md](docs/superpowers/specs/2026-12-30-skills-radar-design.md)

## Live site

https://githubphadnis.github.io/skillsradar/

## Repo layout

```
docs/                    Published site (GitHub Pages serves this folder)
docs/data/radar.json     Generated site data (never hand-edit)
docs/data/history/       One generated snapshot per refresh day (never hand-edit)
docs/data/usage.json     Sanitized internal usage counts (optional; empty file is valid)
tools/radar.py           Vendored radar — do not edit, see tools/PROVENANCE.md
tools/build_site_data.py Radar output + registry + usage -> docs/data/radar.json + history
tools/build_usage.py     Private scorecard -> docs/data/usage.json
tools/registry.json      Stripped public copy of the private framework registry
tools/PROVENANCE.md      Source commit and sha256 of the vendored radar
tests/                   unittest suite
.github/workflows/       ci.yml (tests) and radar.yml (daily refresh)
CREDITS.md               Third-party owners, repos and licences
```

## How the daily refresh works

`.github/workflows/radar.yml` runs `tools/radar.py --json --write --limit 400` on a cron schedule
(daily 06:00 UTC) and on `workflow_dispatch` — the full matched candidate pool (up to the radar
fetch cap: 4 queries × 100 results per page = 400 raw items), not a 25-candidate cutoff. The page
paginates the pool at 25 per page. `tools/build_site_data.py --limit 400` then regenerates
`docs/data/radar.json` and a dated snapshot in `docs/data/history/`. Publishing is clean-run
only: if the radar run exits non-zero or returns a malformed payload, the build and commit steps
never run and the previous good data stays live. Non-fatal issues collected during a build are
written to the `warnings` array in `docs/data/radar.json` and shown in the page's notice bar.
The refresh also fetches star counts for active registry packs via `tools/fetch_stars.py`
(passed to the build with `--stars`), so adopted-pack trend lines have data even when a pack repo
never appears in search results.

## Vendored radar

`tools/radar.py` is copied verbatim from the private `oc_baseline_setup` repository at commit
`b2544c87ffbab2e8c0145e0d0e7478cdd2b79a0b` (`frameworks/radar.py`). To update it, re-copy the file
from `oc_baseline_setup/frameworks/radar.py`, update the commit and sha256 in
`tools/PROVENANCE.md`, and commit. Never edit scoring in `tools/radar.py` here; ranking must stay
identical to the source.

## Updating the public registry copy

`tools/registry.json` holds all 11 entries from the private framework registry — `active`,
`trial`, `candidate` and `tooling` — each stripped to `id`, `status`, `repo` and `evaluated_sha`.
Update it manually: copy those four fields for every registry entry from the private framework
registry, commit the change, and let the next refresh (or a local `build_site_data.py` run)
rebuild the site data. The public page shows only `active` packs; the other entries are kept so
overlap/watch checks still see the full registry.

## Refreshing usage data

Usage trends come from internal scorecard runs. From the repo root:

```
python tools/build_usage.py --scorecard <private scorecard.jsonl> --registry <private registry.json> --packs tools/registry.json --out docs/data/usage.json
```

Commit `docs/data/usage.json`. An empty file (the committed default) is valid and simply leaves
trends in the `collecting` state.

## Enabling GitHub Pages

Run once after the repo is pushed (agent step):

```
gh api -X POST repos/githubphadnis/skillsradar/pages -f "source[branch]=main" -f "source[path]=/docs"
```

If that call is refused or Pages already exists, use the fallback in the repository UI:
Settings → Pages → Source "Deploy from a branch" → branch `main`, folder `/docs` → Save.

## Local preview

```
python -m http.server -d docs 8000
```

Open http://localhost:8000/.

## Licence

MIT — see [LICENSE](LICENSE) and [CREDITS.md](CREDITS.md).
