import json, subprocess, sys, tempfile, unittest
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
        direct = bsd.build_trends(site["adopted"], [], {"packs": {"superpowers": {"clean_runs": {"2026-12-21": 2}}}}, warnings)
        self.assertEqual((direct["superpowers"]["stars"]["state"], direct["superpowers"]["clean_runs"]["points"]),
                         ("collecting", [{"label": "2026-12-21", "value": 2}]))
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

    def test_stars_override_records_pack_absent_from_search(self):
        site = bsd.build_site_data(payload(in_registry=[], candidates=[cand()]), REGISTRY,
                                   history=[], usage=None, stars={"superpowers": 1234})
        stars = site["trends"]["superpowers"]["stars"]
        self.assertEqual((stars["current"], stars["count"], stars["state"]), (1234, 1, "collecting"))

    def test_stars_carry_forward_via_history(self):
        day1 = bsd.build_site_data(payload(generated="2026-12-30", in_registry=[], candidates=[cand()]),
                                   REGISTRY, history=[], usage=None, stars={"superpowers": 100})
        day2 = bsd.build_site_data(payload(generated="2026-12-31", in_registry=[], candidates=[cand()]),
                                   REGISTRY, history=[day1], usage=None, stars={"superpowers": 150})
        s = day2["trends"]["superpowers"]["stars"]
        self.assertEqual((s["count"], s["state"]), (2, "ready"))
        self.assertEqual([pt["value"] for pt in s["points"]], [100, 150])
        no_stars = bsd.build_site_data(payload(generated="2026-12-31", in_registry=[], candidates=[cand()]),
                                       REGISTRY, history=[day1], usage=None, stars=None)
        s2 = no_stars["trends"]["superpowers"]["stars"]
        self.assertEqual((s2["count"], [pt["value"] for pt in s2["points"]]), (1, [100]))

    def _run_same_day_stars(self, tmp, stars_first, stars_second):
        t = Path(tmp)
        pfile = t / "radar.json"
        out = t / "data" / "radar.json"
        hist = t / "data" / "history"
        reg = t / "registry.json"
        reg.write_text(json.dumps(REGISTRY), encoding="utf-8")
        pfile.write_text(json.dumps(payload(in_registry=[], candidates=[cand()])), encoding="utf-8")
        base = ["--radar", str(pfile), "--registry", str(reg), "--out", str(out),
                "--history-dir", str(hist), "--usage", str(t / "missing-usage.json")]
        s1 = t / "stars1.json"; s1.write_text(json.dumps({"stars": stars_first}), encoding="utf-8")
        s2 = t / "stars2.json"; s2.write_text(json.dumps({"stars": stars_second}), encoding="utf-8")
        self.assertEqual(bsd.main(base + ["--stars", str(s1)]), 0)
        first = json.loads(out.read_text(encoding="utf-8"))["trends"]["superpowers"]["stars"]["points"]
        self.assertEqual(first, [{"label": "2026-12-30", "value": 100}])
        self.assertEqual(bsd.main(base + ["--stars", str(s2)]), 0)
        return json.loads(out.read_text(encoding="utf-8"))["trends"]["superpowers"]["stars"]

    def test_partial_stars_same_day_refresh_keeps_prior_point(self):
        with tempfile.TemporaryDirectory() as tmp:
            stars = self._run_same_day_stars(tmp, {"superpowers": 100}, {})
            self.assertEqual(stars["points"], [{"label": "2026-12-30", "value": 100}])
            self.assertEqual((stars["count"], stars["current"]), (1, 100))

    def test_partial_stars_same_day_refresh_overrides_when_present(self):
        with tempfile.TemporaryDirectory() as tmp:
            stars = self._run_same_day_stars(tmp, {"superpowers": 100}, {"superpowers": 150})
            self.assertEqual(stars["points"], [{"label": "2026-12-30", "value": 150}])
            self.assertEqual((stars["count"], stars["current"]), (1, 150))

    def test_scripts_run_directly_from_repo_root(self):
        root = Path(__file__).resolve().parents[1]
        for script in ("tools/build_site_data.py", "tools/build_usage.py"):
            proc = subprocess.run([sys.executable, script, "--help"], cwd=root, capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, script + ": " + proc.stderr)
