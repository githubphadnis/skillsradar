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
