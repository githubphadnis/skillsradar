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

    def test_radar_workflow_fetches_adopted_stars_before_build(self):
        self.assertIn("tools/fetch_stars.py", self.radar)
        self.assertLess(self.radar.index("tools/fetch_stars.py"), self.radar.index("tools/build_site_data.py"))
        self.assertIn("--stars", self.radar)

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
