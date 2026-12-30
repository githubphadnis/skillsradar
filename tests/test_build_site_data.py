import json, subprocess, sys, tempfile, unittest
from pathlib import Path
from tools import build_site_data as bsd, radar

def cand(**over):
    base = {"full_name": "x/y", "repo_url": "https://github.com/x/y", "name": "y",
            "description": "desc", "stars": 60, "licence": "MIT", "licence_status": "pass",
            "pushed_at": "2026-12-29",
            "topics": ["agent-skills"], "flags": [], "reasons": ["MIT +30"], "score": 99,
            "opencode_mentioned": True, "skill_terms": True, "stack_specific": False,
            "skill_md_paths": [], "script_files": [], "sources": ["q1"],
            "archived": False, "fork": False, "in_registry": False}
    base.update(over); return base

def snapshot(generated, candidates, scoring_version=2):
    snap = {"generated": generated, "candidates": candidates}
    if scoring_version is not None:
        snap["scoring_version"] = scoring_version
    return snap

def prev(**over):
    base = {"rank": 1, "full_name": "x/y", "repo_url": "https://github.com/x/y",
            "score": 99, "stars": 60}
    base.update(over); return base

def payload(**over):
    base = {"scoring_version": 2,
            "generated": "2026-12-30", "queries": [{"id": "q1", "query": "topic:agent-skills stars:>=50", "sort": "updated"}],
            "warnings": [], "candidates": [cand()],
            "in_registry": [], "watch": [], "skipped": {"fork": 1, "archived": 0}}
    base.update(over); return base

class BuildSiteDataTests(unittest.TestCase):
    def trend(self, history):
        return bsd.build_site_data(payload(), history=history)["candidates"][0]["trend"]

    def test_shape_rank_reindex_and_key_filtering(self):
        p = payload(candidates=[cand(full_name="a/one", repo_url="https://github.com/a/one"),
                                cand(full_name=""),  # dropped
                                cand(full_name="b/two", repo_url="https://github.com/b/two")])
        site = bsd.build_site_data(p, history=[])
        self.assertEqual(list(site), ["schema_version", "scoring_version", "generated",
                                      "thresholds", "sources", "skipped", "warnings",
                                      "candidates"])
        self.assertEqual(site["schema_version"], 2)
        self.assertEqual(site["scoring_version"], 2)
        self.assertEqual([c["rank"] for c in site["candidates"]], [1, 2])
        self.assertEqual(set(site["candidates"][0]), set(bsd.CANDIDATE_KEYS))
        self.assertIn("trend", site["candidates"][0])
        self.assertIn("licence_status", site["candidates"][0])
        self.assertNotIn("sources", site["candidates"][0]); self.assertNotIn("fork", site["candidates"][0])
        self.assertEqual(site["sources"], p["queries"])
        self.assertEqual(site["thresholds"], bsd.DEFAULT_THRESHOLDS)
        self.assertEqual(site["skipped"], {"fork": 1, "archived": 0})
        self.assertNotIn("adopted", site); self.assertNotIn("in_registry", site); self.assertNotIn("trends", site)

    def test_threshold_defaults_match_radar_parser(self):
        a = radar.build_parser().parse_args([])
        self.assertFalse(hasattr(a, "enrich"))
        self.assertEqual(bsd.DEFAULT_THRESHOLDS, {"min_stars": a.min_stars, "since_days": a.since_days,
                                                  "limit": a.limit, "enrich": "all",
                                                  "sources": a.sources, "watch": not a.no_watch})
        self.assertEqual((a.min_stars, a.since_days, a.limit), (15, 180, 25))

    def test_payload_scoring_version_validation_and_default(self):
        old = payload()
        del old["scoring_version"]
        self.assertEqual(bsd.validate_payload(old)["scoring_version"], 1)
        site = bsd.build_site_data(old, history=[])
        self.assertEqual(site["scoring_version"], 1)
        for bad in ("2", 0, -1, True, None):
            with self.assertRaises(bsd.BuildError):
                bsd.validate_payload(payload(scoring_version=bad))

    def test_candidate_missing_fields_tolerated_and_ranked(self):
        raw = cand(full_name="a/one", repo_url="https://github.com/a/one", description=None,
                   licence=None, licence_status=None, topics=None, stars="x")
        site = bsd.build_site_data(payload(candidates=[raw]), history=[])
        c = site["candidates"][0]
        self.assertEqual((c["description"], c["licence"], c["licence_status"], c["topics"], c["stars"]),
                         ("", "unknown", "blocked", [], 0))
        self.assertEqual(c["trend"], "flat")

    def test_licence_status_mapped_and_blocked_candidates_stay_in_dataset(self):
        raws = [
            cand(full_name="a/pass", repo_url="https://github.com/a/pass", licence_status="pass"),
            cand(full_name="b/review", repo_url="https://github.com/b/review", licence_status="review"),
            cand(full_name="c/blocked", repo_url="https://github.com/c/blocked", licence_status="blocked"),
            cand(full_name="d/missing", repo_url="https://github.com/d/missing", licence_status=None),
            cand(full_name="e/bogus", repo_url="https://github.com/e/bogus", licence_status="weird"),
        ]
        site = bsd.build_site_data(payload(candidates=raws), history=[])
        self.assertEqual([c["licence_status"] for c in site["candidates"]],
                         ["pass", "review", "blocked", "blocked", "blocked"])
        self.assertEqual([c["rank"] for c in site["candidates"]], [1, 2, 3, 4, 5])
        self.assertEqual(len(site["candidates"]), 5)

    def test_no_history_gives_flat(self):
        self.assertEqual(self.trend(None), "flat")
        self.assertEqual(self.trend([]), "flat")
        # future-dated snapshot differs and would be down if used, but must be ignored
        site = bsd.build_site_data(payload(generated="2026-12-30", candidates=[cand()]),
                                   history=[snapshot("2026-12-31", [prev(score=120, rank=5, stars=10)])])
        self.assertEqual([c["trend"] for c in site["candidates"]], ["flat"])

    def test_future_snapshot_is_ignored(self):
        history = [snapshot("2026-12-29", [prev(stars=50)]),
                   snapshot("2026-12-31", [prev(score=120)])]
        self.assertEqual(self.trend(history), "up")

    def test_zero_or_non_int_stars_not_voted(self):
        self.assertEqual(self.trend([snapshot("2026-12-29", [prev(stars=0)])]), "flat")
        self.assertEqual(self.trend([snapshot("2026-12-29", [prev(stars="x")])]), "flat")
        zero = bsd.build_site_data(payload(candidates=[cand(stars=0)]),
                                   history=[snapshot("2026-12-29", [prev(stars=100)])])
        self.assertEqual(zero["candidates"][0]["trend"], "flat")

    def test_rank_worsening_alone_is_down(self):
        cur = {"rank": 5, "full_name": "x/y", "repo_url": "https://github.com/x/y",
               "score": 99, "stars": 60, "trend": "flat"}
        bsd.compute_trends([cur], [snapshot("2026-12-29", [prev(rank=3)])], "2026-12-30", 2)
        self.assertEqual(cur["trend"], "down")

    def test_rank_improvement_alone_is_up(self):
        self.assertEqual(self.trend([snapshot("2026-12-29", [prev(rank=5)])]), "up")

    def test_score_decrease_alone_is_down(self):
        self.assertEqual(self.trend([snapshot("2026-12-29", [prev(score=110)])]), "down")

    def test_stars_increase_with_rank_and_score_equal_is_up(self):
        self.assertEqual(self.trend([snapshot("2026-12-29", [prev(stars=50)])]), "up")

    def test_conflicting_signals_tie_to_flat(self):
        self.assertEqual(self.trend([snapshot("2026-12-29", [prev(score=110, stars=50)])]), "flat")

    def test_equal_signals_are_flat(self):
        self.assertEqual(self.trend([snapshot("2026-12-29", [prev()])]), "flat")

    def test_matches_by_normalized_repo_url(self):
        old = prev(full_name="old/name", repo_url="https://GitHub.com/X/Y.git/", stars=50)
        self.assertEqual(self.trend([snapshot("2026-12-29", [old])]), "up")

    def test_falls_back_to_lowercased_full_name(self):
        old = prev(full_name="X/Y", repo_url="", stars=50)
        self.assertEqual(self.trend([snapshot("2026-12-29", [old])]), "up")
        other_url = prev(full_name="x/y", repo_url="https://github.com/legacy/repo", stars=50)
        self.assertEqual(self.trend([snapshot("2026-12-29", [other_url])]), "up")

    def test_new_candidate_is_flat(self):
        old = prev(full_name="other/repo", repo_url="https://github.com/other/repo", stars=1)
        self.assertEqual(self.trend([snapshot("2026-12-29", [old])]), "flat")

    def test_uses_latest_previous_snapshot_by_date(self):
        older = snapshot("2026-12-20", [prev(score=120)])   # would be down
        newer = snapshot("2026-12-29", [prev(score=90)])    # up
        self.assertEqual(self.trend([newer, older]), "up")
        same_day = snapshot("2026-12-30", [prev(score=120)])
        self.assertEqual(self.trend([newer, same_day]), "up")

    def test_scoring_version_mismatch_is_flat(self):
        v1_snapshot = snapshot("2026-12-29", [prev(score=80, rank=3, stars=50)],
                               scoring_version=1)
        self.assertEqual(self.trend([v1_snapshot]), "flat")

    def test_same_scoring_version_snapshot_used_even_with_other_versions_newer(self):
        older_v2 = snapshot("2026-12-28", [prev(score=80, rank=3, stars=50)],
                            scoring_version=2)
        newer_v1 = snapshot("2026-12-29", [prev(score=120, rank=3, stars=100)],
                            scoring_version=1)
        self.assertEqual(self.trend([older_v2, newer_v1]), "up")

    def test_missing_snapshot_scoring_version_is_treated_as_one(self):
        missing = snapshot("2026-12-29", [prev(score=80, rank=3, stars=50)],
                           scoring_version=None)
        v1_site = bsd.build_site_data(payload(scoring_version=1), history=[missing])
        self.assertEqual(v1_site["candidates"][0]["trend"], "up")
        v2_site = bsd.build_site_data(payload(scoring_version=2), history=[missing])
        self.assertEqual(v2_site["candidates"][0]["trend"], "flat")

    def test_history_snapshot_missing_scoring_version_is_accepted(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            legacy = snapshot("2026-12-29", [prev()], scoring_version=None)
            (t / "2026-12-29.json").write_text(json.dumps(legacy), encoding="utf-8")
            warnings = []
            snaps = bsd.load_history(t, warnings)
            self.assertEqual([s["generated"] for s in snaps], ["2026-12-29"])
            self.assertEqual(warnings, [])

    def test_load_history_skips_invalid_snapshots_with_warning(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            (t / "2026-12-29.json").write_text(json.dumps(snapshot("2026-12-29", [prev()])), encoding="utf-8")
            (t / "2026-12-28.json").write_text(json.dumps({"generated": "2026-12-28"}), encoding="utf-8")
            (t / "2026-12-26.json").write_text("not json", encoding="utf-8")
            (t / "notes.txt").write_text("ignored", encoding="utf-8")
            warnings = []
            snaps = bsd.load_history(t, warnings)
            self.assertEqual([s["generated"] for s in snaps], ["2026-12-29"])
            self.assertEqual(len(warnings), 2)
            self.assertTrue(any("2026-12-28.json" in w and "skipped" in w for w in warnings))
            self.assertTrue(any("2026-12-26.json" in w and "skipped" in w for w in warnings))

    def test_main_writes_site_and_history_and_invalid_payload_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp); pfile = t / "radar.json"; out = t / "data" / "radar.json"; hist = t / "data" / "history"
            hist.mkdir(parents=True)
            (hist / "2026-12-29.json").write_text(json.dumps(snapshot("2026-12-29", [prev(stars=50)])), encoding="utf-8")
            (hist / "2026-12-28.json").write_text(json.dumps({"generated": "2026-12-28"}), encoding="utf-8")
            pfile.write_text(json.dumps(payload()), encoding="utf-8")
            argv = ["--radar", str(pfile), "--out", str(out), "--history-dir", str(hist)]
            self.assertEqual(bsd.main(argv), 0)
            site = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(site["generated"], "2026-12-30")
            self.assertEqual(site["candidates"][0]["trend"], "up")
            self.assertTrue(any("2026-12-28.json" in w for w in site["warnings"]))
            self.assertEqual((hist / "2026-12-30.json").read_text(encoding="utf-8"), out.read_text(encoding="utf-8"))
            written = json.loads((hist / "2026-12-30.json").read_text(encoding="utf-8"))
            self.assertEqual((written["schema_version"], written["scoring_version"]), (2, 2))
            self.assertEqual(written["thresholds"], bsd.DEFAULT_THRESHOLDS)
            before = out.read_bytes()
            pfile.write_text(json.dumps({"generated": "bad-date", "candidates": []}), encoding="utf-8")
            self.assertEqual(bsd.main(argv), 1)
            self.assertEqual(out.read_bytes(), before)
            self.assertEqual(sorted(p.name for p in hist.iterdir()),
                             ["2026-12-28.json", "2026-12-29.json", "2026-12-30.json"])
            pfile.write_text("not json", encoding="utf-8")
            self.assertEqual(bsd.main(argv), 1)
            self.assertEqual(out.read_bytes(), before)

    def test_main_excludes_same_day_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp); pfile = t / "radar.json"; out = t / "data" / "radar.json"; hist = t / "data" / "history"
            hist.mkdir(parents=True)
            (hist / "2026-12-30.json").write_text(json.dumps(snapshot("2026-12-30", [prev(score=120)])), encoding="utf-8")
            pfile.write_text(json.dumps(payload()), encoding="utf-8")
            self.assertEqual(bsd.main(["--radar", str(pfile), "--out", str(out), "--history-dir", str(hist)]), 0)
            self.assertEqual(json.loads(out.read_text(encoding="utf-8"))["candidates"][0]["trend"], "flat")

    def test_write_outputs_writes_history_before_radar(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            calls = []
            original = radar.write_atomic
            def fake(path, content):
                calls.append(Path(path).name)
                if Path(path).name == "2026-12-30.json":
                    raise OSError("disk full")
                original(path, content)
            radar.write_atomic = fake
            try:
                with self.assertRaises(OSError):
                    bsd.write_outputs({"generated": "2026-12-30"}, t / "radar.json", t / "history")
            finally:
                radar.write_atomic = original
            self.assertFalse((t / "radar.json").exists())
            self.assertEqual(calls, ["2026-12-30.json"])

    def test_scripts_run_directly_from_repo_root(self):
        root = Path(__file__).resolve().parents[1]
        for script in ("tools/build_site_data.py",):
            proc = subprocess.run([sys.executable, script, "--help"], cwd=root, capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, script + ": " + proc.stderr)
