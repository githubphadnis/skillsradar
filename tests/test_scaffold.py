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
