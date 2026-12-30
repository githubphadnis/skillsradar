# Skills Radar Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship `githubphadnis/skillsradar` — a static GitHub Pages site in `docs/` that publishes the weekly output of the framework's skill radar (ranked candidates with visible score reasons, adopted-pack strip with update badges, weekly trends, scoring and adoption guidance), refreshed weekly by a GitHub Action from vendored `tools/radar.py`.
**Architecture:** Stdlib-only Python tooling in `tools/` (`radar.py` vendored verbatim from `oc_baseline_setup`, `build_site_data.py` transform, `build_usage.py` scorecard aggregator) produces versioned JSON in `docs/data/`; plain HTML/CSS/JS in `docs/` renders it client-side with no backend and no external requests. A scheduled GitHub Action runs radar, builds data, and commits `docs/data/**`.
**Tech Stack:** Python 3.13 stdlib + `unittest`; plain HTML/CSS/ES2020 JS; GitHub Actions; GitHub Pages (`main` / `docs`).
**Spec:** `docs/superpowers/specs/2026-12-30-skills-radar-design.md`

## Global Constraints
- All site files are static plain HTML/CSS/JS under `docs/`; GitHub Pages serves `docs/` from `main`. No framework build, no backend, no server code.
- Public repo `githubphadnis/skillsradar`, `LICENSE` = MIT (copyright Prakalp).
- Python 3.13 stdlib only (`tools/`, `tests/`); tests run via `python -m unittest discover -s tests -v`; deterministic gate `python %USERPROFILE%\.config\opencode\oc-baseline\verify.py --json` from the repo root.
- No accounts, no submission forms, no telemetry/tracking, no client-side GitHub API calls, no external CDNs/fonts, no auto-install button, no custom domain.
- Publish clean runs only: radar exit 0. Radar exit 3 (partial/rate-limited) or 4 (no data) or 1 must fail the workflow and leave existing `docs/data/radar.json` and `docs/data/history/` untouched. Exit-0 runs with warnings publish the warnings and the page shows a notice.
- `tools/registry.json` is the stripped public copy: **all 11** registry entries contain exactly `{id, status, repo, evaluated_sha}` (active: superpowers, compound-engineering, addyosmani-agent-skills, mattpocock-skills; trial: impeccable, unslop, oil-ui, ponytail; candidate: cloudflare-security-audit, astryx; tooling: skills-cli). The public adopted strip/trends still show only `status == "active"`. No `installed_path`, `notes`, `metrics`, `adopted_skills`, `excluded_skills`, local paths.
- Public adopted strip: only entries with `status == "active"` (filtered in Python, not only by omission from the registry). `trial`/`candidate`/`tooling` entries never appear in public data.
- Scoring, sort, and thresholds are identical to framework `radar.py`. Defaults: min stars 50, since 90 days, limit 25, enrich 5, sources `all`, watch on. `tools/radar.py` is copied verbatim; do not edit its scoring.
- Trending: green = GitHub stars from history snapshots; blue = clean scorecard runs (`outcome == "accepted"`, `ungrounded == 0`, `rework == 0`) per active pack from `docs/data/usage.json`. Fewer than 2 points → "collecting trend (n/2)" plus current value; no invented points. No chart library.
- Attribution: `CREDITS.md` lists every adopted third-party pack/tool with owner, repo link and licence; page has a Credits section; framework credit is plain text "Built with the OC Baseline framework" (no dead link); footer shows MIT.
- No commit/force-push/`--no-verify` beyond the commits and the `git push` steps named in tasks 1–8. Never read or commit private framework files (`.env`, private `registry.json`, private `scorecard.jsonl`).
- Design and plan live under `docs/superpowers/specs/` and `docs/superpowers/plans/` and are committed with the repo.
- Page must never inject data as HTML: no `innerHTML`/`outerHTML`/`insertAdjacentHTML`/`document.write`; `textContent`/DOM APIs only; repo links allowed only when `safeRepoUrl` matches `https://github.com/<owner>/<repo>`. CSP meta tag allows only `'self'` scripts/styles.

## Review Focus
These six input classes/failure modes are implied by the spec but not otherwise exercised; each is pinned to a test added in the owning task (verify them during review):
1. **Malformed or missing `docs/data/radar.json` at runtime** — page must render header, "Radar data unavailable" notice, footer, and not throw. Pinned: `tests/test_site_contract.py::test_app_js_handles_missing_or_malformed_data` (Task 5) + browser check in Task 8.
2. **Partial/empty radar run overwriting good data** — malformed payload or non-zero radar exit must leave `docs/data/radar.json` and history untouched. Pinned: `tests/test_build_site_data.py::test_invalid_payload_writes_nothing` (Task 3) and `tests/test_workflows.py::test_radar_step_runs_before_build_and_fails_job` (Task 7).
3. **XSS via repo descriptions/topics/names** — data rendered with DOM text APIs only, repo URLs allowlisted, no inline script/handlers. Pinned: `tests/test_site_contract.py::test_no_html_injection_apis_or_inline_handlers` and `::test_csp_meta_present` (Task 5).
4. **Missing/empty/invalid `usage.json`** — trends show collecting state, never crash or invent points. Pinned: `tests/test_build_site_data.py::test_missing_or_invalid_usage_yields_collecting` (Task 3) and `tests/test_build_usage.py::test_empty_or_missing_scorecard_is_valid` (Task 4); committed `docs/data/usage.json` is the empty valid shape.
5. **Non-active entries surfacing in the public adopted strip/trends** — `tools/registry.json` holds all 11 stripped entries, and `build_site_data` filters `status == "active"` for adopted/trends (and `radar.py` overlap/watch still see all 11). Pinned: `tests/test_radar_vendor.py::test_stripped_registry_public_shape` (Task 2) and `tests/test_build_site_data.py::test_adopted_only_active_entries` (Task 3).
6. **Candidate with missing description/licence/topics or missing `full_name`** — defaults applied, nameless candidates dropped and remaining ranks re-indexed. Pinned: `tests/test_build_site_data.py::test_candidate_missing_fields_tolerated_and_ranked` (Task 3).

---

Preconditions: `C:\projects\skillsradar` exists with the OC Baseline installed, `main` branch, `.gitignore`, and both `docs/superpowers/specs/2026-12-30-skills-radar-design.md` and this plan at `docs/superpowers/plans/2026-12-30-skills-radar.md` present. Every command runs from `C:\projects\skillsradar`.

### Task 1: Repo scaffold, gate config, LICENSE, CREDITS

**Files:**
- Create: `.opencode/oc-baseline/verify.json`, `LICENSE`, `CREDITS.md`, `README.md`, `tests/__init__.py`, `tests/test_scaffold.py`

**Interfaces:**
- Consumes: nothing.
- Produces: verify gate step `python-unittest`; `tests/__init__.py` so `python -m unittest tests.test_x -v` works.

- [ ] **Step 1: Write the failing test** — `tests/test_scaffold.py`:
```python
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class ScaffoldTests(unittest.TestCase):
    def test_verify_config_is_strict_json_with_unittest_step(self):
        cfg = json.loads((ROOT / ".opencode/oc-baseline/verify.json").read_text(encoding="utf-8"))
        self.assertEqual(cfg["schema_version"], 1)
        self.assertEqual(cfg["adapters"], [])  # auto python adapter would plan pytest
        names = [c["name"] for c in cfg["commands"]]
        self.assertIn("python-unittest", names)

    def test_license_and_credits(self):
        lic = (ROOT / "LICENSE").read_text(encoding="utf-8")
        self.assertIn("MIT License", lic)
        credits = (ROOT / "CREDITS.md").read_text(encoding="utf-8")
        for repo in ("obra/superpowers", "EveryInc/compound-engineering-plugin",
                     "addyosmani/agent-skills", "mattpocock/skills"):
            self.assertIn(repo, credits)
            self.assertIn("MIT", credits)

    def test_spec_and_plan_are_present(self):
        self.assertTrue((ROOT / "docs/superpowers/specs/2026-12-30-skills-radar-design.md").is_file())
        self.assertTrue((ROOT / "docs/superpowers/plans/2026-12-30-skills-radar.md").is_file())
```
- [ ] **Step 2: Run test to verify it fails** — `python -m unittest tests.test_scaffold -v` → fails with `FileNotFoundError` for `verify.json`/`LICENSE`.
- [ ] **Step 3: Create files**
  - `.opencode/oc-baseline/verify.json` (strict JSON, no comments):
```json
{
  "schema_version": 1,
  "adapters": [],
  "commands": [
    {
      "name": "python-unittest",
      "run": ["{python}", "-m", "unittest", "discover", "-s", "tests", "-v"],
      "timeout_seconds": 120
    }
  ],
  "options": {}
}
```
  - `LICENSE`: standard MIT License text, `Copyright (c) 2026 Prakalp`.
  - `CREDITS.md`: `# Credits` + table `Component | Owner | Repo | Licence` with the four active packs (superpowers — Jesse Vincent (obra), `https://github.com/obra/superpowers`, MIT; compound-engineering — Every Inc., `https://github.com/EveryInc/compound-engineering-plugin`, MIT; addyosmani-agent-skills — Addy Osmani, `https://github.com/addyosmani/agent-skills`, MIT; mattpocock-skills — Matt Pocock, `https://github.com/mattpocock/skills`, MIT) plus the framework's trial/design packs used internally (impeccable — pbakaus, `https://github.com/pbakaus/impeccable`, Apache-2.0; unslop — heydamir, `https://github.com/heydamir/unslop`, CC-BY-4.0; oil-ui — oil-oil, `https://github.com/oil-oil/oil-ui`, MIT; ponytail — DietrichGebert, `https://github.com/DietrichGebert/ponytail`, MIT). Rule sentence: every entry must have owner, repo link and licence; use the owner display name only when sourced, otherwise the GitHub handle. No ownership claims over third-party content; notices preserved.
  - `README.md` skeleton with headings: `# Skills Radar`, `## Live site`, `## Repo layout`, `## How the weekly refresh works`, `## Updating the public registry copy`, `## Refreshing usage data`, `## Enabling GitHub Pages`, `## Local preview`, `## Licence`.
  - `tests/__init__.py` (empty).
- [ ] **Step 4: Run tests + gate** — `python -m unittest discover -s tests -v` passes (3 tests); `python %USERPROFILE%\.config\opencode\oc-baseline\verify.py --json` → exit 0, one step `python-unittest` passed.
- [ ] **Step 5: Commit** — `git add .opencode/oc-baseline/verify.json LICENSE CREDITS.md README.md tests/__init__.py tests/test_scaffold.py docs/superpowers` then `git commit -m "Scaffold skillsradar repo, verify gate, licence and credits"`.

### Task 2: Vendor radar, stripped registry, provenance

**Files:**
- Create: `tools/__init__.py`, `tools/radar.py` (verbatim copy of `C:\projects\oc_baseline_setup\frameworks\radar.py`), `tools/registry.json`, `tools/PROVENANCE.md`, `tests/test_radar_vendor.py`

**Interfaces:**
- Consumes: `oc_baseline_setup` at commit `b2544c87ffbab2e8c0145e0d0e7478cdd2b79a0b` (radar.py added in `cd2bac7`).
- Produces: importable `tools.radar` (`build_parser`, `load_registry`, `write_atomic`, `normalize_repo_url`, `RadarError`, `main`, scoring constants); `tools/registry.json` in the shape `radar.load_registry` accepts.

- [ ] **Step 1: Write the failing test** — `tests/test_radar_vendor.py`:
```python
import hashlib
import json
import unittest
from pathlib import Path
from tools import radar

ROOT = Path(__file__).resolve().parents[1]
PUBLIC_FIELDS = {"id", "status", "repo", "evaluated_sha"}
SOURCE_COMMIT = "b2544c87ffbab2e8c0145e0d0e7478cdd2b79a0b"


class RadarVendorTests(unittest.TestCase):
    def test_provenance_pins_vendored_sha256_and_source_commit(self):
        prov = (ROOT / "tools/PROVENANCE.md").read_text(encoding="utf-8")
        digest = hashlib.sha256((ROOT / "tools/radar.py").read_bytes()).hexdigest()
        self.assertIn(f"sha256: {digest}", prov)
        self.assertIn(SOURCE_COMMIT, prov)

    def test_scoring_defaults_and_exit_codes_intact(self):
        args = radar.build_parser().parse_args([])
        self.assertEqual((args.min_stars, args.since_days, args.limit, args.enrich, args.sources),
                         (50, 90, 25, 5, "all"))
        self.assertFalse(args.no_watch)
        self.assertEqual(radar.ALLOWED_LICENCES, {"MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause",
                                                  "ISC", "0BSD", "CC-BY-4.0", "CC0-1.0", "Unlicense"})
        self.assertEqual(radar.main(["--sources", "nope"]), 1)  # RadarError -> exit 1
        with self.assertRaises(SystemExit) as cm:
            radar.main(["--definitely-not-a-flag"])
        self.assertEqual(cm.exception.code, 2)  # argparse usage

    def test_stripped_registry_public_shape(self):
        reg = json.loads((ROOT / "tools/registry.json").read_text(encoding="utf-8"))
        ids = [e["id"] for e in reg["entries"]]
        self.assertEqual(ids, ["superpowers", "compound-engineering", "addyosmani-agent-skills",
                               "mattpocock-skills", "impeccable", "unslop", "oil-ui", "ponytail",
                               "cloudflare-security-audit", "astryx", "skills-cli"])
        self.assertEqual([e["id"] for e in reg["entries"] if e["status"] == "active"],
                         ["superpowers", "compound-engineering", "addyosmani-agent-skills", "mattpocock-skills"])
        for entry in reg["entries"]:
            self.assertEqual(set(entry), PUBLIC_FIELDS)
            self.assertIn(entry["status"], {"active", "trial", "candidate", "tooling"})
            self.assertRegex(entry["evaluated_sha"], r"^[0-9a-f]{40}$")
            self.assertTrue(entry["repo"].startswith("https://github.com/"))
        raw = (ROOT / "tools/registry.json").read_text(encoding="utf-8")
        for forbidden in ("installed_path", "notes", "metrics", "adopted_skills", "excluded_skills", "C:\\\\"):
            self.assertNotIn(forbidden, raw)
        self.assertEqual(radar.load_registry(ROOT / "tools/registry.json")["entries"][0]["id"], "superpowers")
```
- [ ] **Step 2: Run test to verify it fails** — `python -m unittest tests.test_radar_vendor -v` → `ModuleNotFoundError: tools`.
- [ ] **Step 3: Implement**
  - Create empty `tools/__init__.py`; copy `frameworks/radar.py` byte-for-byte to `tools/radar.py` (do not edit it).
  - `tools/registry.json`:
```json
{
  "schema_version": 1,
  "updated_at": "2026-12-30",
  "entries": [
    {"id": "superpowers", "status": "active", "repo": "https://github.com/obra/superpowers", "evaluated_sha": "522986dabe61efd8bee711a6ffe30df679cf6195"},
    {"id": "compound-engineering", "status": "active", "repo": "https://github.com/EveryInc/compound-engineering-plugin", "evaluated_sha": "968d5ad445a5f8d4844f3174a0834606cf334373"},
    {"id": "addyosmani-agent-skills", "status": "active", "repo": "https://github.com/addyosmani/agent-skills", "evaluated_sha": "702dac3bb2282d8c88c003acb15070e21331cd08"},
    {"id": "mattpocock-skills", "status": "active", "repo": "https://github.com/mattpocock/skills", "evaluated_sha": "a4351dd7ce7ab86cc94a183efb05abaccbae2470"},
    {"id": "impeccable", "status": "trial", "repo": "https://github.com/pbakaus/impeccable", "evaluated_sha": "4216d6b1d942f86182a098b63badabaff4019138"},
    {"id": "unslop", "status": "trial", "repo": "https://github.com/heydamir/unslop", "evaluated_sha": "86c7e48a902b3ebab404a79489efdf16ae068773"},
    {"id": "oil-ui", "status": "trial", "repo": "https://github.com/oil-oil/oil-ui", "evaluated_sha": "5c8578209764900df93fba6762cd74ba88e23cab"},
    {"id": "ponytail", "status": "trial", "repo": "https://github.com/DietrichGebert/ponytail", "evaluated_sha": "c01848810e995f356b91dfcf5d1d24fa8c5dda67"},
    {"id": "cloudflare-security-audit", "status": "candidate", "repo": "https://github.com/cloudflare/security-audit-skill", "evaluated_sha": "ff8913ca900023b4b50b7d0db54fb9c321d7d29f"},
    {"id": "astryx", "status": "candidate", "repo": "https://github.com/meta/astryx", "evaluated_sha": "80022d1ce71fd5fbbb752968b98480f46463b177"},
    {"id": "skills-cli", "status": "tooling", "repo": "https://github.com/vercel-labs/skills", "evaluated_sha": "cf40f6eb937e8ec9212250622e95d59b276f6802"}
  ]
}
```
  - `tools/PROVENANCE.md`: source repo `oc_baseline_setup`, source path `frameworks/radar.py`, source commit `b2544c87ffbab2e8c0145e0d0e7478cdd2b79a0b` (added in `cd2bac7`), vendored date 2026-12-30, line `sha256: <sha256 of tools/radar.py bytes>`, sync rule: re-copy verbatim, update sha256 and commit; scoring must remain identical.
- [ ] **Step 4: Run tests** — `python -m unittest tests.test_radar_vendor -v` passes (3 tests).
- [ ] **Step 5: Commit** — `git add tools/__init__.py tools/radar.py tools/registry.json tools/PROVENANCE.md tests/test_radar_vendor.py` → `git commit -m "Vendor radar.py with provenance and stripped public registry"`.

### Task 3: `tools/build_site_data.py` — radar JSON → site dataset with history and trends

**Files:**
- Create: `tools/build_site_data.py`, `tests/test_build_site_data.py`

**Interfaces:**
- Consumes: radar `--json` payload (`generated`, `queries`, `warnings`, `candidates`, `in_registry`, `watch`, `skipped`); `tools/registry.json`; `docs/data/usage.json` (optional); history snapshots in `docs/data/history/YYYY-MM-DD.json` (same site shape).
- Produces (consumed by Tasks 5–7 and the JS app):
  - `SCHEMA_VERSION = 1`; `DEFAULT_THRESHOLDS = {"min_stars": 50, "since_days": 90, "limit": 25, "enrich": 5, "sources": "all", "watch": True}`; `class BuildError(Exception)`.
  - `load_json(path: Path) -> object`; `validate_payload(payload: object) -> dict` (raises `BuildError`: must be dict with `generated` as `YYYY-MM-DD`, `candidates`/`in_registry`/`watch`/`queries`/`warnings` lists, `skipped` dict).
  - `map_candidate(raw: object) -> dict | None` → exactly keys `rank, full_name, repo_url, name, description, score, stars, licence, pushed_at, topics, flags, reasons, opencode_mentioned, skill_terms, stack_specific, skill_md_paths, script_files`; unknown keys dropped; defaults: description `""`, licence `"unknown"`, topics/flags/reasons/skill_md_paths/script_files `[]`, stars/score `0` (non-int → `0`); `None` when `full_name` is missing/blank.
  - `build_adopted(registry: dict, watch: list[dict]) -> list[dict]` → entries with `registry status == "active"` only, keys `id, status, repo, evaluated_sha, head, update_available`; `head` = watch `head_sha` or `None`; `update_available` = watch bool or `None` when unwatched; watch items not active or not in registry dropped; order = registry order.
  - `build_trends(adopted: list[dict], snapshots: list[dict], usage: dict | None, warnings: list[str]) -> dict` → `{id: {"stars": {"points": [{"label": "YYYY-MM-DD", "value": int}], "count": int, "state": "ready"|"collecting", "current": int|None}, "clean_runs": {"points": [...], "count": int, "state": ..., "current": int|None}}}`. `state == "ready"` iff `len(points) >= 2`. Stars points from each snapshot's `in_registry + candidates` matched by `radar.normalize_repo_url(repo_url)` against the pack's normalized `repo`; snapshots without the pack are skipped (no invented points). Clean-run points from `usage["packs"][id]["clean_runs"]` sorted by week key; non-int/negative values skipped. `snapshots` includes prior history plus the current site (current date replaces any same-date snapshot).
  - `load_history(history_dir: Path) -> list[dict]` (only `YYYY-MM-DD.json`; unreadable/invalid snapshots skipped, reason appended to warnings).
  - `build_site_data(payload: dict, registry: dict, thresholds: dict | None = None, usage: dict | None = None, history: list[dict] | None = None) -> dict` → top-level keys in order `schema_version, generated, thresholds, sources, skipped, warnings, candidates, adopted, in_registry, trends`; `sources` = payload `queries`; `warnings` = payload warnings + build warnings (invalid usage adds `"usage.json ignored: <reason>"`); candidates and in_registry mapped, `rank` re-indexed 1..n after dropping nameless entries.
  - `write_outputs(site: dict, out_path: Path, history_dir: Path) -> None` — `json.dumps(site, indent=2, ensure_ascii=False) + "\n"` written atomically (reuse `radar.write_atomic`) to `out_path` and `history_dir / f"{site['generated']}.json"`.
  - `main(argv: list[str] | None = None) -> int` — flags `--radar PATH` (required), `--registry PATH` default `tools/registry.json`, `--out PATH` default `docs/data/radar.json`, `--history-dir PATH` default `docs/data/history`, `--usage PATH` default `docs/data/usage.json`, `--min-stars`, `--since-days`, `--limit`, `--enrich`, `--sources`, `--no-watch`; returns 0 ok, 1 `BuildError`/bad input (prints `error: ...` to stderr, writes nothing).

- [ ] **Step 1: Write the failing tests** — `tests/test_build_site_data.py` (helpers + tests; exact assertions):
```python
import json, tempfile, unittest
from pathlib import Path
from tools import build_site_data as bsd, radar

def cand(**over):
    base = {"full_name": "x/y", "repo_url": "https://github.com/x/y", "name": "y",
            "description": "desc", "stars": 60, "licence": "MIT", "pushed_at": "2026-12-29",
            "topics": ["agent-skills"], "flags": [], "reasons": ["MIT +30"], "score": 99,
            "opencode_mentioned": True, "skill_terms": True, "stack_specific": False,
            "skill_md_paths": [], "script_files": [], "sources": ["q1"],
            "archived": False, "fork": False, "in_registry": False}
    base.update(over); return base

SP = "https://github.com/obra/superpowers"

def payload(**over):
    base = {"generated": "2026-12-30", "queries": [{"id": "q1", "query": "topic:agent-skills stars:>=50", "sort": "updated"}],
            "warnings": [], "candidates": [cand()],
            "in_registry": [cand(full_name="obra/superpowers", repo_url=SP, name="superpowers", stars=1234)],
            "watch": [{"id": "superpowers", "status": "active", "repo": SP,
                       "evaluated_sha": "522986dabe61efd8bee711a6ffe30df679cf6195",
                       "head_sha": "a" * 40, "update_available": True}],
            "skipped": {"fork": 1, "archived": 0}}
    base.update(over); return base

REGISTRY = {"entries": [
    {"id": "superpowers", "status": "active", "repo": SP, "evaluated_sha": "522986dabe61efd8bee711a6ffe30df679cf6195"},
    {"id": "impeccable", "status": "trial", "repo": "https://github.com/pbakaus/impeccable", "evaluated_sha": "4" * 40}]}

class BuildSiteDataTests(unittest.TestCase):
    def test_shape_rank_reindex_and_key_filtering(self):
        p = payload(candidates=[cand(full_name="a/one", repo_url="https://github.com/a/one"),
                                cand(full_name=""),  # dropped
                                cand(full_name="b/two", repo_url="https://github.com/b/two")])
        site = bsd.build_site_data(p, REGISTRY, history=[], usage=None)
        self.assertEqual(list(site), ["schema_version", "generated", "thresholds", "sources",
                                      "skipped", "warnings", "candidates", "adopted", "in_registry", "trends"])
        self.assertEqual(site["schema_version"], 1)
        self.assertEqual([c["rank"] for c in site["candidates"]], [1, 2])
        self.assertNotIn("sources", site["candidates"][0]); self.assertNotIn("fork", site["candidates"][0])
        self.assertEqual(site["sources"], p["queries"])
        self.assertEqual(site["thresholds"], bsd.DEFAULT_THRESHOLDS)
        self.assertEqual(site["skipped"], {"fork": 1, "archived": 0})

    def test_threshold_defaults_match_radar_parser(self):
        a = radar.build_parser().parse_args([])
        self.assertEqual(bsd.DEFAULT_THRESHOLDS, {"min_stars": a.min_stars, "since_days": a.since_days,
                                                  "limit": a.limit, "enrich": a.enrich,
                                                  "sources": a.sources, "watch": not a.no_watch})

    def test_candidate_missing_fields_tolerated_and_ranked(self):
        raw = cand(full_name="a/one", repo_url="https://github.com/a/one", description=None, licence=None, topics=None, stars="x")
        site = bsd.build_site_data(payload(candidates=[raw]), REGISTRY, history=[], usage=None)
        c = site["candidates"][0]
        self.assertEqual((c["description"], c["licence"], c["topics"], c["stars"]), ("", "unknown", [], 0))

    def test_adopted_only_active_entries(self):
        p = payload(watch=payload()["watch"] + [
            {"id": "impeccable", "status": "trial", "repo": "https://github.com/pbakaus/impeccable",
             "evaluated_sha": "4" * 40, "head_sha": "b" * 40, "update_available": False}])
        site = bsd.build_site_data(p, REGISTRY, history=[], usage=None)
        self.assertEqual([a["id"] for a in site["adopted"]], ["superpowers"])
        self.assertEqual(set(site["adopted"][0]), {"id", "status", "repo", "evaluated_sha", "head", "update_available"})
        self.assertEqual(site["adopted"][0]["head"], "a" * 40)
        self.assertTrue(site["adopted"][0]["update_available"])
        # active pack with no watch item -> nulls, not dropped
        site2 = bsd.build_site_data(payload(watch=[]), REGISTRY, history=[], usage=None)
        self.assertEqual((site2["adopted"][0]["head"], site2["adopted"][0]["update_available"]), (None, None))

    def test_stars_trend_uses_history_and_dedupes_current_date(self):
        prev = bsd.build_site_data(payload(generated="2026-12-23"), REGISTRY, history=[], usage=None)
        site = bsd.build_site_data(payload(), REGISTRY, history=[prev, prev], usage=None)
        stars = site["trends"]["superpowers"]["stars"]
        self.assertEqual(stars["points"], [{"label": "2026-12-23", "value": 1234}, {"label": "2026-12-30", "value": 1234}])
        self.assertEqual((stars["count"], stars["state"], stars["current"]), (2, "ready", 1234))
        site_same = bsd.build_site_data(payload(), REGISTRY, history=[site], usage=None)
        self.assertEqual(site_same["trends"]["superpowers"]["stars"]["count"], 2)  # same-date snapshot replaced

    def test_missing_or_invalid_usage_yields_collecting(self):
        site = bsd.build_site_data(payload(), REGISTRY, history=[], usage=None)
        cr = site["trends"]["superpowers"]["clean_runs"]
        self.assertEqual((cr["points"], cr["state"], cr["current"]), ([], "collecting", None))
        warnings = []
        self.assertIsNone(bsd.build_trends(site["adopted"], [], {"packs": {"superpowers": {"clean_runs": {"2026-12-21": 2}}}}, warnings))
        one = bsd.build_site_data(payload(), REGISTRY, history=[],
                                  usage={"generated": "2026-12-30", "packs": {"superpowers": {"clean_runs": {"2026-12-21": 2}}}})
        self.assertEqual(one["trends"]["superpowers"]["clean_runs"]["state"], "collecting")
        self.assertEqual(one["trends"]["superpowers"]["clean_runs"]["current"], 2)
        bad = bsd.build_site_data(payload(), REGISTRY, history=[], usage={"packs": "nope"})
        self.assertTrue(any("usage.json ignored" in w for w in bad["warnings"]))
        self.assertEqual(bad["trends"]["superpowers"]["clean_runs"]["state"], "collecting")

    def test_main_writes_site_and_history_and_invalid_payload_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp); pfile = t / "radar.json"; out = t / "data" / "radar.json"; hist = t / "data" / "history"
            pfile.write_text(json.dumps(payload()), encoding="utf-8")
            argv = ["--radar", str(pfile), "--registry", "tools/registry.json", "--out", str(out),
                    "--history-dir", str(hist), "--usage", str(t / "missing-usage.json")]
            self.assertEqual(bsd.main(argv), 0)
            site = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(site["generated"], "2026-12-30")
            self.assertEqual((hist / "2026-12-30.json").read_text(encoding="utf-8"), out.read_text(encoding="utf-8"))
            before = out.read_bytes()
            pfile.write_text(json.dumps({"generated": "bad-date", "candidates": []}), encoding="utf-8")
            self.assertEqual(bsd.main(argv), 1)
            self.assertEqual(out.read_bytes(), before)
            self.assertEqual(sorted(p.name for p in hist.iterdir()), ["2026-12-30.json"])
            pfile.write_text("not json", encoding="utf-8")
            self.assertEqual(bsd.main(argv), 1)
            self.assertEqual(out.read_bytes(), before)
```
- [ ] **Step 2: Run tests to verify they fail** — `python -m unittest tests.test_build_site_data -v` → `ModuleNotFoundError: tools.build_site_data`.
- [ ] **Step 3: Implement `tools/build_site_data.py`** with the signatures and rules in Interfaces. Notes: use `radar.write_atomic` for both writes; exclude the current `generated` date from loaded history inside `main` before passing to `build_site_data`; usage loaded via `load_json` inside try/except `OSError`/`ValueError`/`BuildError` → treated as `None` with the warning reason (missing usage file is silent, not a warning); validate usage is a dict with `packs` dict and each `clean_runs` a dict of `str -> int >= 0`, else warning; `main` argparse errors exit 2 automatically, `BuildError` prints `error: <msg>` to stderr and returns 1.
- [ ] **Step 4: Run tests to verify they pass** — `python -m unittest tests.test_build_site_data -v` passes (7 tests); full suite passes.
- [ ] **Step 5: Commit** — `git add tools/build_site_data.py tests/test_build_site_data.py` → `git commit -m "Add build_site_data transform with history snapshots and trend series"`.

### Task 4: `tools/build_usage.py` — sanitized clean-run aggregates from private scorecard

**Files:**
- Create: `tools/build_usage.py`, `docs/data/usage.json`, `tests/test_build_usage.py`

**Interfaces:**
- Consumes: private scorecard JSONL (record fields `id, date, target, task, notes, intent_confirmed, iterations, ungrounded, rework, outcome`; `outcome` ∈ `accepted|partial|rejected`), private full `registry.json` (entries with `adopted_skills`), `tools/registry.json` (public packs).
- Produces: `docs/data/usage.json` shape `{"generated": "YYYY-MM-DD", "packs": {"<pack-id>": {"clean_runs": {"<week-start YYYY-MM-DD>": N}}}}` (counts only, no titles/notes/paths). Functions: `CLEAN_OUTCOME = "accepted"`, `is_clean_run(record: dict) -> bool` (`outcome == "accepted" and ungrounded == 0 and rework == 0`), `week_start(date_str: str) -> str` (Monday of the ISO week), `load_scorecard(path: Path) -> list[dict]` (missing file → `[]`; validates every field as `scorecard.py` does, raises `UsageError` on bad line), `load_registry(path: Path) -> dict`, `public_pack_ids(packs_registry: dict) -> set[str]` (`status == "active"`), `map_target(target: str, registry: dict) -> str | None` (exact entry `id`; else the single entry whose `adopted_skills` contains `target`; multiple matches → `None`), `build_usage(records, full_registry, packs_registry, today: str | None = None) -> dict`, `main(argv=None) -> int` (flags `--scorecard PATH` required, `--registry PATH` required, `--packs PATH` default `tools/registry.json`, `--out PATH` default `docs/data/usage.json`, `--today YYYY-MM-DD` optional; returns 0 ok, 1 error with nothing written).

- [ ] **Step 1: Write the failing tests** — `tests/test_build_usage.py`:
```python
import json, tempfile, unittest
from pathlib import Path
from tools import build_usage as bu

ROOT = Path(__file__).resolve().parents[1]

def rec(**over):
    base = {"schema_version": 1, "id": "2026-12-01-001", "date": "2026-12-01", "target": "ce-plan",
            "task": "plan a feature", "intent_confirmed": True, "iterations": 1,
            "ungrounded": 0, "rework": 0, "outcome": "accepted", "notes": "internal detail"}
    base.update(over); return base

FULL = {"entries": [
    {"id": "compound-engineering", "status": "active", "adopted_skills": ["ce-plan", "ce-debug"]},
    {"id": "superpowers", "status": "active", "adopted_skills": ["brainstorming"]},
    {"id": "impeccable", "status": "trial", "adopted_skills": ["impeccable"]}]}
PACKS = {"entries": [{"id": "compound-engineering", "status": "active"}, {"id": "superpowers", "status": "active"}]}

class BuildUsageTests(unittest.TestCase):
    def test_week_start_is_monday(self):
        self.assertEqual(bu.week_start("2026-12-30"), "2026-12-28")
        self.assertEqual(bu.week_start("2026-12-28"), "2026-12-28")

    def test_clean_run_aggregation_and_target_mapping(self):
        records = [rec(), rec(id="2026-12-01-002", target="ce-debug", ungrounded=1),
                   rec(id="2026-12-01-003", target="brainstorming", rework=2),
                   rec(id="2026-12-01-004", target="compound-engineering", outcome="rejected"),
                   rec(id="2026-12-07-001", date="2026-12-07", target="compound-engineering")]
        usage = bu.build_usage(records, FULL, PACKS, today="2026-12-30")
        self.assertEqual(usage, {"generated": "2026-12-30",
                                 "packs": {"compound-engineering": {"clean_runs": {"2026-11-30": 1, "2026-12-07": 1}}}})

    def test_non_active_and_unknown_targets_ignored(self):
        records = [rec(target="impeccable"), rec(id="x2", target="never-heard-of-it")]
        self.assertEqual(bu.build_usage(records, FULL, PACKS, today="2026-12-30")["packs"], {})

    def test_empty_or_missing_scorecard_is_valid(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "usage.json"
            self.assertEqual(bu.main(["--scorecard", str(Path(tmp) / "missing.jsonl"), "--registry",
                                      str(ROOT / "tools/registry.json"), "--packs", str(ROOT / "tools/registry.json"),
                                      "--out", str(out), "--today", "2026-12-30"]), 0)
            self.assertEqual(json.loads(out.read_text(encoding="utf-8")), {"generated": "2026-12-30", "packs": {}})

    def test_malformed_record_exits_1_and_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp); sc = t / "scorecard.jsonl"; out = t / "usage.json"
            reg = t / "full.json"; reg.write_text(json.dumps(FULL), encoding="utf-8")
            out.write_text('{"keep": true}', encoding="utf-8")
            sc.write_text(json.dumps(rec(outcome="great")) + "\n", encoding="utf-8")
            self.assertEqual(bu.main(["--scorecard", str(sc), "--registry", str(reg),
                                      "--packs", str(ROOT / "tools/registry.json"), "--out", str(out)]), 1)
            self.assertEqual(out.read_text(encoding="utf-8"), '{"keep": true}')

    def test_committed_usage_file_is_valid_empty_shape(self):
        data = json.loads((ROOT / "docs/data/usage.json").read_text(encoding="utf-8"))
        self.assertEqual(set(data), {"generated", "packs"})
        self.assertIsInstance(data["packs"], dict)
        self.assertRegex(data["generated"], r"^\d{4}-\d{2}-\d{2}$")
```
- [ ] **Step 2: Run tests to verify they fail** — `python -m unittest tests.test_build_usage -v` → `ModuleNotFoundError`.
- [ ] **Step 3: Implement `tools/build_usage.py`** per Interfaces (mirror `scorecard.py` validation messages loosely; `load_scorecard` raises `UsageError` on first bad line with line number; `main` writes atomically via `radar.write_atomic` only after successful build). Create `docs/data/usage.json` with `{"generated": "2026-12-30", "packs": {}}`.
- [ ] **Step 4: Run tests** — `python -m unittest tests.test_build_usage -v` passes (6 tests).
- [ ] **Step 5: Commit** — `git add tools/build_usage.py docs/data/usage.json tests/test_build_usage.py` → `git commit -m "Add sanitized usage export and seed empty usage.json"`.

### Task 5: Static site shell — HTML, CSS, JS (candidates, filters, adopted strip, guidance)

**Files:**
- Create: `docs/index.html`, `docs/assets/styles.css`, `docs/assets/app.js`, `docs/.nojekyll`, `tests/test_site_contract.py`

**Interfaces:**
- Consumes: `docs/data/radar.json` at relative URL `data/radar.json` (fetch), acting on Task 3's shape (`generated`, `thresholds`, `sources`, `skipped`, `warnings`, `candidates[]`, `adopted[]`, `in_registry`, `trends`).
- Produces: stable DOM anchors used by Task 6 and the contract tests — ids `last-generated`, `status-notice`, `candidates`, `search`, `filter-opencode`, `filter-licence`, `filter-hide-flagged`, `sort`, `candidate-list`, `adopted`, `adopted-strip`, `trends`, `trends-list`, `how-we-score`, `how-to-adopt`, `credits`. JS entry `init()`; helpers `DATA_URL = "data/radar.json"`, `DATA_UNAVAILABLE_MESSAGE = "Radar data unavailable"`, `safeRepoUrl(url)`, `filterCandidates(candidates, state)`, `renderCandidates(site)`, `renderAdopted(site)`, `showNotice(message)`.

- [ ] **Step 1: Write the failing tests** — `tests/test_site_contract.py`:
```python
import re, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
IDS = ["last-generated", "status-notice", "candidates", "search", "filter-opencode",
       "filter-licence", "filter-hide-flagged", "sort", "candidate-list", "adopted",
       "adopted-strip", "trends", "trends-list", "how-we-score", "how-to-adopt", "credits"]

class SiteContractTests(unittest.TestCase):
    def setUp(self):
        self.html = (DOCS / "index.html").read_text(encoding="utf-8")
        self.js = (DOCS / "assets/app.js").read_text(encoding="utf-8")
        self.css = (DOCS / "assets/styles.css").read_text(encoding="utf-8")

    def test_index_has_required_ids_and_relative_assets(self):
        for i in IDS:
            self.assertIn(f'id="{i}"', self.html)
        self.assertIn('href="assets/styles.css"', self.html)
        self.assertIn('src="assets/app.js"', self.html)
        self.assertIn("viewport", self.html)
        self.assertTrue((DOCS / ".nojekyll").exists())

    def test_no_html_injection_apis_or_inline_handlers(self):
        for bad in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval("):
            self.assertNotIn(bad, self.js)
        self.assertIn("textContent", self.js)
        self.assertIsNone(re.search(r"\son[a-z]+\s*=", self.html))
        self.assertIsNone(re.search(r"\sstyle\s*=", self.html))
        self.assertIsNone(re.search(r"<script(?![^>]*\bsrc=)", self.html))

    def test_csp_meta_present(self):
        m = re.search(r'<meta http-equiv="Content-Security-Policy" content="([^"]+)"', self.html)
        self.assertIsNotNone(m)
        policy = m.group(1)
        self.assertIn("default-src 'self'", policy)
        self.assertIn("script-src 'self'", policy)

    def test_no_external_resources_or_libraries(self):
        self.assertIsNone(re.search(r'(?:src|href)="https?://', self.html))
        self.assertNotIn("@import", self.css)
        self.assertNotIn("http", self.css.replace("http-equiv", ""))
        urls = [u for u in re.findall(r"https?://[^\s\"'`]+", self.js)]
        self.assertEqual({u for u in urls if not u.startswith("https://github.com/")}, set())

    def test_app_js_uses_relative_data_url_and_safe_links(self):
        self.assertIn('"data/radar.json"', self.js)
        self.assertIn("https://github.com/", self.js)
        self.assertIn("safeRepoUrl", self.js)
        self.assertNotIn('href="/', self.html)

    def test_app_js_handles_missing_or_malformed_data(self):
        self.assertIn('DATA_UNAVAILABLE_MESSAGE = "Radar data unavailable"', self.js)
        self.assertIn(".catch(", self.js)
        self.assertIn("status-notice", self.js)
        # renders static parts even when fetch fails: init sets last-generated before load resolves
        self.assertIn("last-generated", self.js)

    def test_content_sections_present(self):
        for text in ("Skills Radar", "How we score", "How to adopt", "Credits",
                     "Built with the OC Baseline framework", "MIT"):
            self.assertIn(text, self.html)
        self.assertIn("prefers-reduced-motion", self.css)
```
- [ ] **Step 2: Run test to verify it fails** — `python -m unittest tests.test_site_contract -v` → `FileNotFoundError` on `docs/index.html`.
- [ ] **Step 3: Implement**
  - `docs/index.html`: `<!doctype html><html lang="en">`, `<meta charset>`, viewport, CSP meta `default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; base-uri 'none'; form-action 'none'`; `<link rel="stylesheet" href="assets/styles.css">`; `<script src="assets/app.js" defer></script>`. Sections in order: header (`<h1>Skills Radar</h1>`, tagline "Agent skills worth adopting — scored weekly from GitHub", `<p id="last-generated">`, `<p id="thresholds-line">`); `<div id="status-notice" role="status" hidden>`; candidates section heading "Candidates", labelled search input, checkboxes/select (`#filter-opencode` "OpenCode-mentioned only", `#filter-licence` "Any licence" option + populated at runtime, `#filter-hide-flagged` "Hide flagged", `#sort` options score/stars/pushed), `<ol id="candidate-list">`; adopted section heading "Adopted packs" with `<div id="adopted-strip">` and link to `#how-to-adopt`; trends section heading "Trending (adopted packs)" with legend "green = GitHub stars (public usage) · blue = clean scorecard runs (internal usage)" and `<div id="trends-list">`; `#how-we-score` with scoring table matching radar rules (licence, activity, skill terms, SKILL.md enrich, opencode mention, stars, stack, registry overlap), thresholds + `<ul id="query-list">` rendered from `sources`, honest-limits list; `#how-to-adopt` four steps (Find a candidate → Manual checklist → Trial with a scorecard → Keep or retire) plus "not auto-install, not a marketplace"; `#credits` (static list of third-party pack names/owners matching `CREDITS.md` plus "Built with the OC Baseline framework" and MIT); footer "Skills Radar · MIT · data generated <date>". No inline handlers, no `style=` attributes, no inline script.
  - `docs/assets/styles.css`: plain responsive CSS (system font stack, max-width ~72rem, mobile breakpoint, AA contrast, `@media (prefers-reduced-motion: reduce)` disabling transitions, chips/badges/cards for candidates and adopted strip, `.status-notice` styling, focus-visible outlines). Visual direction per design skills; no `@import`, no external fonts.
  - `docs/assets/app.js` (no modules needed, plain script, no dependencies):
```js
"use strict";
const DATA_URL = "data/radar.json";
const DATA_UNAVAILABLE_MESSAGE = "Radar data unavailable";
function safeRepoUrl(url) { /* only https://github.com/<owner>/<repo> -> url else null */ }
function filterCandidates(candidates, state) { /* query over full_name+description+topics (lowercase), opencodeOnly, licence, hideFlagged, sort: score|stars|pushed */ }
function showNotice(message) { /* sets #status-notice textContent, hidden=false */ }
function renderCandidates(site) { /* builds elements via createElement/textContent; rank, safe link full_name, description, score, reason chips, stars/licence/pushed meta, flag badges; empty -> "No candidates match these filters." */ }
function renderAdopted(site) { /* card per adopted: id, safe repo link, status, badge text: update_available true "update available" / false "up to date" / null "not checked" */ }
function renderStatic(site) { /* last-generated, thresholds-line from site.thresholds, query-list from site.sources, warnings notice when site.warnings.length > 0, licence select options from candidates */ }
async function init() { /* wires filter controls -> renderCandidates; fetch(DATA_URL).then(r => { if (!r.ok) throw new Error(String(r.status)); return r.json(); }).then(site => { validate candidates/adopted arrays else throw; renderStatic; renderCandidates; renderAdopted; if (typeof renderTrends === "function") renderTrends(site); }).catch(() => showNotice(DATA_UNAVAILABLE_MESSAGE)); */ }
document.addEventListener("DOMContentLoaded", init);
```
  - `docs/.nojekyll` (empty).
- [ ] **Step 4: Run tests** — `python -m unittest tests.test_site_contract -v` passes (7 tests); full suite and gate pass. Manual preview: `python -m http.server -d docs 8000` (page shows "Radar data unavailable" until data exists — expected).
- [ ] **Step 5: Commit** — `git add docs/index.html docs/assets/styles.css docs/assets/app.js docs/.nojekyll tests/test_site_contract.py` → `git commit -m "Add static site shell with candidates, filters, adopted strip and guidance"`.

### Task 6: Trending sparklines

**Files:**
- Modify: `docs/index.html`, `docs/assets/app.js`, `docs/assets/styles.css`
- Create: `tests/test_trends_render.py`

**Interfaces:**
- Consumes: Task 3 `trends` shape — `trends["<pack-id>"]["stars"|"clean_runs"] = {"points": [{"label": str, "value": int}], "count": int, "state": "ready"|"collecting", "current": int|null}`.
- Produces: `renderTrends(site)` and pure `renderSparkline(points, label)` in `app.js` (returns an `<svg>` element via `document.createElementNS("http://www.w3.org/2000/svg", ...)`, `viewBox="0 0 120 32"`, `role="img"`, `aria-label`, one `<polyline>`; flat line at mid-height when all values equal); DOM anchors `.trend-card[data-pack-id]`, `.trend-svg`, `.trend-table`.

- [ ] **Step 1: Write the failing tests** — `tests/test_trends_render.py`:
```python
import re, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"

class TrendsRenderTests(unittest.TestCase):
    def setUp(self):
        self.js = (DOCS / "assets/app.js").read_text(encoding="utf-8")
        self.html = (DOCS / "index.html").read_text(encoding="utf-8")
        self.css = (DOCS / "assets/styles.css").read_text(encoding="utf-8")

    def test_sparkline_built_with_svg_namespace_polyline_and_no_library(self):
        self.assertIn('"http://www.w3.org/2000/svg"', self.js)
        self.assertIn("createElementNS", self.js)
        self.assertIn('"polyline"', self.js)
        self.assertIn("function renderSparkline(points, label)", self.js)
        for lib in ("chart.js", "d3", "plotly", "Highcharts"):
            self.assertNotIn(lib, self.js.lower())
        self.assertIsNone(re.search(r"<svg[^>]*>", self.html))  # built at runtime, not markup

    def test_trend_cards_cover_stars_and_clean_runs_with_collecting_state(self):
        self.assertIn("function renderTrends(site)", self.js)
        self.assertIn("function renderSparkline(points, label)", self.js)
        self.assertIn("collecting trend (", self.js)
        self.assertIn('"ready"', self.js)
        self.assertIn("stars", self.js)
        self.assertIn("clean_runs", self.js)
        self.assertIn("aria-label", self.js)
        self.assertIn("trend-card", self.js)
        self.assertIn("dataset.packId", self.js)

    def test_accessible_fallback_table_and_legend(self):
        self.assertIn("trend-table", self.js)
        self.assertIn("details", self.js)
        self.assertIn("green = GitHub stars (public usage)", self.html)
        self.assertIn("blue = clean scorecard runs (internal usage)", self.html)

    def test_no_animation_dependency_and_reduced_motion_respected(self):
        self.assertIn("prefers-reduced-motion", self.css)
        self.assertNotIn("requestAnimationFrame", self.js)
        self.assertNotIn("setInterval", self.js)

    def test_render_trends_wired_into_init_after_adopted(self):
        self.assertLess(self.js.index("renderAdopted("), self.js.index("renderTrends("))
```
- [ ] **Step 2: Run test to verify it fails** — `python -m unittest tests.test_trends_render -v` → assertions fail (`renderSparkline` / `renderTrends` absent).
- [ ] **Step 3: Implement**
  - In `app.js`: `renderSparkline(points, label)` maps points to coordinates (`min`/`max` normalization, equal values → flat mid-line, `points.length >= 2` guaranteed by caller), builds `svg` with `createElementNS`, `setAttribute("role", "img")`, `setAttribute("aria-label", label)`, `viewBox`, `polyline` with `stroke-width`, no inline `style=` attributes (attributes only). `renderTrends(site)` iterates `site.adopted` in order, for each metric `stars` (color class `spark-stars`, missing → empty) and `clean_runs` (`spark-clean`): builds `.trend-card` (`dataset.packId = entry.id`), pack name + caption, if `trend.state === "ready"` append `renderSparkline(...)` else `.trend-collecting` text `collecting trend (${trend.count}/2)` plus current value or "no data yet"; always append `<details class="trend-table"><summary>Data table</summary>` table with label/value rows (empty state: "No points yet"). Append to `#trends-list`. Add `renderTrends` import via the existing `typeof renderTrends === "function"` call in `init` (function declaration is hoisted — fine).
  - `styles.css`: `.spark-stars { stroke: #1a7f37; }`, `.spark-clean { stroke: #0969da; }` (AA on white; adjust with design skills if needed while keeping green/blue semantics), card layout, no animation.
  - `index.html`: adjust legend markup if needed to match exact test strings.
- [ ] **Step 4: Run tests** — `python -m unittest tests.test_trends_render -v` passes (5 tests); full suite passes.
- [ ] **Step 5: Commit** — `git add docs/index.html docs/assets/app.js docs/assets/styles.css tests/test_trends_render.py` → `git commit -m "Render adopted-pack trend sparklines with collecting state and table fallback"`.

### Task 7: GitHub Actions — weekly radar refresh and CI

**Files:**
- Create: `.github/workflows/radar.yml`, `.github/workflows/ci.yml`, `tests/test_workflows.py`

**Interfaces:**
- Consumes: `tools/radar.py`, `tools/build_site_data.py`, `tools/registry.json` (never private data; `build_usage.py` is not run in CI).
- Produces: workflow `radar` (schedule + manual) committing `docs/data/**`; workflow `ci` running unittest.

- [ ] **Step 1: Write the failing tests** — `tests/test_workflows.py`:
```python
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.radar = (ROOT / ".github/workflows/radar.yml").read_text(encoding="utf-8")
        self.ci = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")

    def test_radar_workflow_schedule_dispatch_and_permissions(self):
        self.assertIn('cron: "0 6 * * 1"', self.radar)
        self.assertIn("workflow_dispatch", self.radar)
        self.assertIn("contents: write", self.radar)
        self.assertIn('python-version: "3.13"', self.radar)
        self.assertNotIn("--force", self.radar)
        self.assertNotIn("--no-verify", self.radar)
        self.assertNotIn("build_usage", self.radar)

    def test_radar_step_runs_before_build_and_fails_job(self):
        self.assertIn("GITHUB_TOKEN", self.radar)
        radar_i = self.radar.index("tools/radar.py")
        build_i = self.radar.index("tools/build_site_data.py")
        commit_i = self.radar.index("git commit")
        self.assertLess(radar_i, build_i)
        self.assertLess(build_i, commit_i)
        self.assertIn('--json', self.radar)
        # radar step has no `|| true`/`continue-on-error` that would hide non-zero exits
        self.assertNotIn("continue-on-error", self.radar)
        self.assertNotIn("|| true", self.radar)

    def test_radar_workflow_commits_only_when_data_changed(self):
        self.assertIn("git diff --cached --quiet", self.radar)
        self.assertIn("git add docs/data", self.radar)
        self.assertIn("Update radar data", self.radar)
        self.assertIn("git push", self.radar)

    def test_ci_workflow_runs_unittest(self):
        self.assertIn("pull_request", self.ci)
        self.assertIn("push", self.ci)
        self.assertIn("python -m unittest discover -s tests", self.ci)
        self.assertIn('python-version: "3.13"', self.ci)
```
- [ ] **Step 2: Run test to verify it fails** — `python -m unittest tests.test_workflows -v` → `FileNotFoundError`.
- [ ] **Step 3: Implement**
  - `.github/workflows/radar.yml`:
```yaml
name: radar
on:
  schedule:
    - cron: "0 6 * * 1"
  workflow_dispatch: {}
permissions:
  contents: write
concurrency:
  group: radar
  cancel-in-progress: false
jobs:
  refresh:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.13"
      - name: Run radar
        env:
          GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}
        run: python tools/radar.py --json --write --out "$RUNNER_TEMP/radar.json"
      - name: Build site data
        run: python tools/build_site_data.py --radar "$RUNNER_TEMP/radar.json" --registry tools/registry.json --out docs/data/radar.json --history-dir docs/data/history --usage docs/data/usage.json
      - name: Commit data
        run: |
          git config user.name "github-actions[bot]"
          git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
          git add docs/data
          if git diff --cached --quiet; then echo "no data change"; exit 0; fi
          git commit -m "Update radar data $(date -u +%Y-%m-%d)"
          git push
```
  (Default bash `-e` fails the step and job on radar exit 1/3/4, so the build step never runs and `docs/data` is untouched.)
  - `.github/workflows/ci.yml`:
```yaml
name: ci
on:
  push:
    branches: [main]
  pull_request: {}
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.13"
      - run: python -m unittest discover -s tests -v
```
- [ ] **Step 4: Run tests** — `python -m unittest tests.test_workflows -v` passes (4 tests); full suite and gate pass.
- [ ] **Step 5: Commit** — `git add .github/workflows/radar.yml .github/workflows/ci.yml tests/test_workflows.py` → `git commit -m "Add weekly radar refresh workflow and CI test workflow"`.

### Task 8: Docs, first data, publish, Pages, browser verification, scorecard

**Files:**
- Modify: `README.md`, `CREDITS.md`, `AGENTS.md` (project-specific notes section only)
- Create (generated): `docs/data/radar.json`, `docs/data/history/<YYYY-MM-DD>.json`

**Interfaces:**
- Consumes: all previous tasks; operator Pages setting; private framework on `C:\projects\oc_baseline_setup` for scorecard entries.
- Produces: live site at `https://githubphadnis.github.io/skillsradar/` with real data; documented refresh/adoption procedures.

- [ ] **Step 1: Finish docs**
  - `README.md`: replace skeleton — live URL; repo layout tree (`docs/` site, `docs/data/` committed data, `tools/` radar + build scripts + stripped registry + `PROVENANCE.md`, `tests/`, `CREDITS.md`); how the weekly refresh works (cron Monday 06:00 UTC + `workflow_dispatch`, clean-run-only publishing, warnings shown on page); vendored radar source commit `b2544c87ffbab2e8c0145e0d0e7478cdd2b79a0b` + "re-copy from `oc_baseline_setup/frameworks/radar.py`, update `tools/PROVENANCE.md` sha256, never edit scoring"; how to update `tools/registry.json` (copy `id,status,repo,evaluated_sha` for all 11 registry entries — active/trial/candidate/tooling — from the private framework registry; manual, commit; the public page shows only active packs); how to refresh usage (`python tools/build_usage.py --scorecard <private scorecard.jsonl> --registry <private registry.json> --packs tools/registry.json --out docs/data/usage.json`, then commit `docs/data/usage.json`; empty file valid); enabling Pages (Settings → Pages → Source "Deploy from a branch", branch `main`, folder `/docs` — operator step); local preview (`python -m http.server -d docs 8000`, open `http://localhost:8000/`); licence MIT; link `CREDITS.md`.
  - `CREDITS.md`: verify table complete (Task 1 rows) and rule line; add framework note ("Built with the OC Baseline framework" — private repo, no dead link).
  - `AGENTS.md`: fill "Project-specific notes": stack (`Python 3.13 stdlib`, plain HTML/CSS/JS), test command `python -m unittest discover -s tests -v`, gate command, key directories (`docs/` published, `docs/data/` generated by `tools/build_site_data.py`, `tools/radar.py` vendored do-not-edit), generated-files rule (never hand-edit `docs/data/radar.json` or `docs/data/history/`).
- [ ] **Step 2: Produce first real data** (prefer local; fall back to Action if GitHub API is rate-limited unauthenticated):
  - `python tools/radar.py --json --write --out %TEMP%\radar.json` (exit 0 required; if exit 3 add a temporary `GITHUB_TOKEN` env name per operator rules or skip to the Action path).
  - `python tools/build_site_data.py --radar %TEMP%\radar.json` → writes `docs/data/radar.json` and `docs/data/history/<date>.json`.
  - Verify: `python -c "import json;d=json.load(open('docs/data/radar.json',encoding='utf-8'));print(d['generated'], len(d['candidates']), [a['id'] for a in d['adopted']], {k:v['stars']['state'] for k,v in d['trends'].items()})"` → generated date today, ≤25 candidates, exactly the four active ids, stars `collecting`.
- [ ] **Step 3: Local browser verification (blocking before push acceptance)** — `python -m http.server -d docs 8000`, then in a real browser at desktop width and ~375px mobile width: page loads with no console errors; "last generated" date visible; thresholds and query list visible; all candidates render with rank, repo link, description, score, reason chips; search narrows list; OpenCode filter, licence filter, hide-flagged toggle, and sort each change the list; empty filter state message shows; adopted strip shows 4 packs with update badge or "not checked"; trend cards show "collecting trend (n/2)" and current stars (no invented line); `Data table` expands; keyboard tab order reaches all controls; temporarily rename `docs/data/radar.json` → page shows "Radar data unavailable" without console crash, then restore. Record the evidence.
- [ ] **Step 4: Commit and push** — `git add README.md CREDITS.md AGENTS.md docs/data` → `git commit -m "Add first radar data and complete docs"`; create the public repo and push: `gh repo create githubphadnis/skillsradar --public --source . --remote origin --push` (if remote already exists: `git push -u origin main`). Confirm `ci` and (after Pages enable) no red runs.
- [ ] **Step 5: Enable GitHub Pages via `gh api` and verify live (operator click only as fallback)** — after the first push: `gh api -X POST repos/githubphadnis/skillsradar/pages -f "source[branch]=main" -f "source[path]=/docs"` (if it already exists, use `--method PUT`; a 409/422 "already exists" response is acceptable). Poll the build a bounded number of times (e.g. up to 10 checks, 15 s apart): `gh api repos/githubphadnis/skillsradar/pages/builds/latest --jq .status` until `built` (or `built` after a `queued`/`building`). If the API call is refused for permissions (403) or the build never succeeds, STOP and record the blocker for the operator: repo Settings → Pages → Source "Deploy from a branch" → `main` / `/docs` → Save (do not retry in a loop). Then verify live: `curl -sI https://githubphadnis.github.io/skillsradar/` → 200; `curl -s https://githubphadnis.github.io/skillsradar/data/radar.json | python -c "import json,sys;d=json.load(sys.stdin);print(d['generated'],len(d['candidates']))"`; open the live URL in a browser and repeat the Step 3 checklist. Optionally trigger the Action (`gh workflow run radar.yml --repo githubphadnis/skillsradar`) and confirm a green run with no unexpected data diff.
- [ ] **Step 6: Acceptance check against spec** — Pages URL loads; data generated today; ≤25 candidates (25 when GitHub returns enough); adopted strip shows 4 packs with badges; search + filters work; "last generated" visible; workflow green; README explains layout + refresh. Run gate once more: `python %USERPROFILE%\.config\opencode\oc-baseline\verify.py --json` → exit 0.
- [ ] **Step 7: Scorecard entries (private framework, from `C:\projects\oc_baseline_setup`)** — record design/build/ship tasks, e.g. `python frameworks/scorecard.py add --target ce-plan --task "Skills Radar design and plan" --iterations 1 --ungrounded 0 --rework 0 --outcome accepted --intent-confirmed yes --notes "skillsradar"`; repeat for the build task target (`subagent-driven-development` or the acting skill) and ship task; do not commit private framework files unless the framework repo's own rules ask.

---

## Open questions / blockers for the orchestrator
- **Owner display names in `CREDITS.md`:** only Jesse Vincent (obra), Every Inc., Addy Osmani and Matt Pocock are sourced by the design brief. impeccable, unslop, oil-ui and ponytail have no sourced legal names — Task 1 uses GitHub handles (`pbakaus`, `heydamir`, `oil-oil`, `DietrichGebert`) rather than inventing names; operator may supply proper names later.
- **Pages enablement** is attempted agent-side via `gh api` in Task 8 Step 5; operator click (Settings → Pages → main /docs) is only the fallback if the API is refused.
- **Radar scoring vs framework registry:** the public stripped registry carries all 11 entries, so `overlap:` flags and release watch cover the full registry exactly as in the framework; the public adopted strip/trends still render only `status == "active"` entries (4). Document this in README.
- **`--target` names for scorecard entries** (Task 8 Step 7) follow the framework's target mapping in the private registry; orchestrator picks the actual acting skill/framework targets.

**Skipped / not checked (ponytail):** no visual design decisions are pinned here (Task 5 leaves colours/type/spacing to the design skills; only accessibility, CSP, green/blue semantics and no-external-assets are fixed); the JS sparkline math is not executed by the Python suite — it is covered by contract tests plus the Task 8 browser checklist, so a JS regression would only be caught there. Risk: the first real radar run needs GitHub API access (unauthenticated may rate-limit → exit 3); fallback is pushing and triggering `workflow_dispatch` so the Action runs with `GITHUB_TOKEN`.
