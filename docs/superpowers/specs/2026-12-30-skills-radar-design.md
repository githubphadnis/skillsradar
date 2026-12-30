# Skills Radar — design

- Date: 2026-12-30
- Owner: Prakalp (GitHub `githubphadnis`, personal repo)
- Status: draft for approval (brainstorming gate — nothing built yet)

## Intent and why

Publish the weekly output of our skill radar as a small public web product: **Skills Radar** — a page that ranks candidate agent skills/tools found by the framework's radar and shows why each one scored what it did.

Why now: (1) ship a real product in the AI-skills space with a real audience (developers adopting agent skills); (2) prove the delivery framework on a greenfield product (design, architecture, security, tests, shipping, scorecard); (3) make the radar's curation and scoring transparent instead of another opaque list.

What success looks like: a live site at `https://githubphadnis.github.io/skillsradar/`, baselined from the framework, refreshed weekly by a GitHub Action; a visitor can scan the ranked candidates, search/filter, see the scoring, and click through to source repos; adopted packs show an "update available" badge; the next action for a visitor is obvious (read the rules → inspect a repo → adopt deliberately).

## Goals

- v0 = static public site, hosted free on GitHub Pages from the new public repo `githubphadnis/skillsradar` (owner: personal).
- Data refreshed weekly by a GitHub Action (also manual `workflow_dispatch`); committed JSON; no backend.
- Ranking/scoring identical to `C:\projects\oc_baseline_setup\frameworks\radar.py` (reuse; no divergent re-implementation; a pinned vendored copy in the new repo with provenance).
- Clear "how we score" and "how to adopt" sections on the page; show "last generated" date, thresholds and the query set used.
- Mobile-responsive, accessible markup, fast static load; **no tracking/telemetry**, no secrets in the client.
- The new repo is installed with the OC Baseline (`install.py --target`), uses the framework's skills, and records scorecard entries for the meaningful tasks.
- **Credits and attribution**: the page and the repo credit every third-party owner — a `CREDITS.md` in the repo listing each adopted pack, skill and tool with owner, repo link and licence (e.g. obra / Jesse Vincent, Every Inc., Addy Osmani, Matt Pocock, and the design-skill owners); the public page gets a `Credits` section; every candidate row names/showcases the owner and links the repo; licence notices are preserved (MIT attributions, Apache-2.0 NOTICE for impeccable, CC-BY-4.0 credit for unslop). No ownership claims over third-party content.

## Non-goals (v0)

- No user accounts, submissions, voting, comments, email capture, or database.
- No server/backend; no browser-side GitHub API calls; no live re-scan on load.
- No scoring research/redesign — thresholds stay as `radar.py` defaults (min stars 50, since 90 days, 25 results, enrich 5, watch on).
- No auto-install or auto-adopt; no "install this skill" button.
- No custom domain/DNS (operator can add later); no monetization.

## Anti-goals (v0 fails if…)

- A visitor cannot tell why a repo is ranked where it is (score with reasons must be visible).
- The page looks AI-generic or contains invented names, numbers, testimonials or claims (design skills criteria; everything sourced).
- The site needs a server, a secret, or a third-party tracker to work.
- The weekly refresh breaks silently or content goes stale without a visible "last generated" date.
- The site's data diverges from `frameworks/radar.py` output (single source of truth).

## Constraints

- Hosting: GitHub Pages, served from the repo's `docs/` folder on `main` (operator enables Pages in repo settings once).
- Data lives in the repo as versioned JSON: `docs/data/radar.json` (latest) plus `docs/data/history/YYYY-MM-DD.json` snapshots.
- Radar: copy `frameworks/radar.py` from `oc_baseline_setup` (MIT, ours) to `tools/radar.py` in the new repo; record source commit SHA + sync note in README. The Action runs it with the Action's `GITHUB_TOKEN` (never client-side). Radar module stays importable for tests.
- Stack: plain HTML/CSS/JS (no framework build required) — design skills target plain HTML/CSS well and Pages serves it directly. Python 3.13 stdlib-only for the data/tooling scripts (matches repo conventions), unit tests with `unittest`.
- Action: `schedule` weekly (Monday ~06:00 UTC) + `workflow_dispatch`; steps: checkout, setup Python, run radar (`--json`), map to site data shape, update history copy, commit only when changed, push to `main` with `contents: write`. Never force-push; no secrets committed.
- Accessibility: semantic headings, keyboard-usable filters, contrast AA, `prefers-reduced-motion` respected; no motion needed for content.
- Attribution: framework credit link to `oc_baseline_setup`; third-party skill licences noted on methodology section; repo licence MIT.

## Approaches considered

1. **Static site + weekly Action — CHOSEN.** New public repo, plain HTML/CSS/JS in `docs/`, JSON data committed, Action refreshes it, GitHub Pages. Trades: no dynamic features (no accounts/history charts beyond JSON snapshots); wins: ships fast, zero ops, tiny security surface, design skills apply directly, rules are inspectable.
2. **FastAPI app on notcoolio (Docker/Portainer, SQLite history, API).** Trades: needs operator deploy + domain + uptime + security surface, slower to first ship; wins: dynamic history/trends/API. Rejected for v0 — no reason to pay that cost before the site exists.
3. **Hybrid: static now, server later.** Chosen as data discipline: JSON in `docs/data/` uses a clean shape a future backend could serve unchanged. Nothing thrown away.

Why 1: fastest real ship with an actual audience; the scoring transparency does the differentiation; backend can come later if there is a reason.

## What a visitor sees (v0 page)

- **Header:** "Skills Radar" + one-line promise (e.g. "Agent skills worth adopting — scored weekly from GitHub"). Line showing last generated date, thresholds and sources.
- **Candidates:** ranked list (default by score): rank, repo name linking to GitHub, one-line description, score with visible reason chips (e.g. `MIT +30`, `pushed 3d +15`, `OpenCode +15`, `SKILL.md +15`, `overlap:… -10`), stars, licence, last push, flags as subtle badges. Search box + a couple of filters (e.g. OpenCode-mentioned only, licence, hide flagged) + optionally sort by stars/pushed. Client-side only.
- **Adopted packs:** strip/table of registry entries with status and "update available" badge (from radar watch data), linking to methodology.
- **Trending (adopted packs):** for each active adopted pack, a small inline-SVG sparkline pair — **green line = public usage = GitHub stars over weekly history snapshots**; **blue line = internal usage = clean runs per week from scorecard records where outcome=accepted, ungrounded=0, rework=0** (aggregate counts per pack, exported sanitized from the private framework as `docs/data/usage.json`; counts only, no internal detail). With fewer than 2 weekly points, show "collecting trend (n/2)" plus the current value instead of a line. No chart library; accessible table/aria fallback; respects `prefers-reduced-motion`; no invented historical data.
- **How we score:** scoring table + thresholds + query set; honest limits section (stars are weak; heuristic; human review after).
- **How to adopt:** 3–4 steps (candidate → manual checklist → trial with scorecard → keep/retire); explicitly not auto-install, not a marketplace.
- **Footer:** generated by Skills Radar · framework link · MIT.
- Empty/error states: if `radar.json` missing or warnings exist in data, the page shows that gracefully (last generated date still visible).

## Data shape (v0)

`docs/data/radar.json`:
`{"schema_version":1,"generated":"YYYY-MM-DD","thresholds":{...},"sources":[...],"skipped":{...},"warnings":[...],"candidates":[{"rank","full_name","repo_url","name","description","score","stars","licence","pushed_at","topics","flags":[...],"reasons":[...],"opencode_mentioned","skill_terms","stack_specific","skill_md_paths":[...],"script_files":[...]}],"adopted":[{"id","status","repo","evaluated_sha","head","update_available"}],"in_registry":[...]}`
(built from `radar.py --json` output; a small Python build script maps/validates it and copies to `docs/data/history/<date>.json`).

`docs/data/usage.json`: sanitized weekly aggregate — `{"generated":"YYYY-MM-DD","packs":{"<pack-id>":{"clean_runs":{"<week>":N}}...}}`.
The stars series comes from the history snapshots (`docs/data/history/YYYY-MM-DD.json`); the usage export is produced by a small helper in the private framework (out of this repo) and committed/pulled in when available. An empty usage file is valid (trending shows the collecting state).

## Weekly refresh

`.github/workflows/radar.yml`: cron weekly + `workflow_dispatch`; run `python tools/radar.py --json` with `GITHUB_TOKEN`, transform/validate (`tools/build_site_data.py`), commit `docs/data/**` when changed, push to `main`. A separate `ci.yml` (optional for v0) may run the Python tests on PR/push.

## Testing and verification

- Python `unittest` suite: data transform (radar JSON → site JSON shape, rank re-indexing, missing-field tolerance), history snapshot write, HTML/data contract sanity (e.g. the page references `data/radar.json`), Action file has the expected commands, vendored `tools/radar.py` matches the recorded source SHA.
- Trend rendering tests: absent history → collecting state; 2+ points → polyline coordinates sane; usage export parsing; no invented points.
- Deterministic gate: repo's `.opencode/oc-baseline/verify.json` (Python steps) runs tests; `verify.py --json` used per task.
- Browser verification before calling it shipped: load the page locally and on Pages URL; search/filter works; mobile width; no console errors; accessibility spot check; scores/reasons visible.
- Acceptance: Pages URL loads; data generated today; 25 candidates; adopted strip shows update badges; search + filters work; "last generated" visible; Action ran green; README explains repo layout + how to refresh; scorecard entries recorded for design/build/ship tasks.

## Left to the builder

- Visual direction and exact layout/typography/colour (use the installed design skills: impeccable primary; oil-ui for direction/screenshot review; unslop for cleanup), within the anti-goals above.
- Component/section structure, filters set and interaction details, icon/flag wording, date formatting, empty states.
- Action schedule minute choice, commit message style, whether to run tests in CI as well; enabling Pages is operator work documented in README.
- Any small helper scripts/tests needed; anything not listed above that makes it simpler while respecting goals/non-goals.

## Builder-check resolutions (2026-12-30, orchestrator calls; operator may override)

- **Registry source for the public repo.** `oc_baseline_setup` is a private GitHub repo, so the Action cannot read it and a public framework link would 404. Resolution: vendor a **stripped** `tools/registry.json` into `skillsradar` with only `{id, status, repo, evaluated_sha}` per entry (no `installed_path`, `notes`, `excluded_skills`, `metrics`, no local paths); update it when adoptions change (manual/tooling; document in README). The public framework credit is plain text ("Built with the OC Baseline framework") with no dead link; a link can be added if that repo is made public later.
- **Weekly Action on partial/empty radar runs.** Publish only clean runs (radar exit 0). On exit 3 (rate-limited partial) or 4 (no data) the workflow fails and leaves the last good `docs/data/radar.json` untouched; no history snapshot is written from a partial run. Exit-0 runs that still carry warnings publish those warnings in the data and show a notice on the page. The page always shows the data's generated date; no silent staleness.
- **Public "Adopted packs" strip.** Only registry entries with `status: active` (superpowers, compound-engineering, addyosmani-agent-skills, mattpocock-skills) appear on the public page, with the update-available badge from the watch data. `trial` / `candidate` / `tooling` entries stay internal (not shown publicly).
- Amendment 2026-12-30: refresh cadence changed from weekly to daily (cron 0 6 * * *); operator decision.
- Amendment 2026-12-30: candidates are the full matched pool (radar --limit 400 per run, the 4-query × 100 fetch cap); the page paginates 25 per page instead of a 25-candidate cutoff.
- Amendment 2026-12-30 (2): adopted packs, trend series, stars and usage export removed from the public data/page; per-candidate trend arrows (up/flat/down) added; site data keys: schema_version, generated, thresholds, sources, skipped, warnings, candidates.

## Amendment 2026-12-30 (3): scoring v2, licence gate UI

- `tools/radar.py` v2 (`scoring_version: 2`) replaces the v1 additive rules with three gates (0 points): (a) SKILL.md gate — only repos with at least one verified SKILL.md are listed; checked-none or unverifiable repos are excluded; (b) licence gate — permissive allowlist (MIT, Apache-2.0, BSD-2-Clause, BSD-3-Clause, ISC, 0BSD, CC-BY-4.0, CC0-1.0, Unlicense) passes, weak copyleft (MPL-2.0, LGPL-*, CC-BY-SA-*) is `review`, everything else including GPL/AGPL/unknown/none is `blocked`; (c) registry gate — already-registered or adopted repos are not ranked (tracked for upstream updates), name overlap is an informational flag only.
- Signals score verified candidates from a zero baseline, max 75: verified SKILL.md +35; stars ≥1000 +20 / ≥250 +12 / ≥75 +6; freshness from the GitHub pushed date ≤30d +10 / ≤90d +5; multi-skill depth (≥2 SKILL.md paths or ≥1 script file) +10. OpenCode mention is a filter only and stack scope is a tag only. Enrichment runs for every candidate (`enrich: all`); defaults are min stars 15 and since 180 days.
- Site data adds top-level `scoring_version` and per-candidate `licence_status`; trend arrows compare only snapshots with the same scoring version, so rows stay flat until a same-version earlier snapshot exists.
- Page: blocked-licence candidates are hidden by default behind an unchecked "Show blocked licences" toggle; review and blocked rows show a `licence review` / `licence blocked` badge. "How we score" documents gates, signals, non-scoring facets and honest limits (triage not audit; pushed date counts churn; licence visibility; scoring-versioned trends; missing metadata defaults).
