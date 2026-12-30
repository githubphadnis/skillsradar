import contextlib, datetime, io, json, os, tempfile, unittest
from pathlib import Path
from unittest import mock
from tools import fetch_stars as fs

REGISTRY = {"entries": [
    {"id": "superpowers", "status": "active", "repo": "https://github.com/obra/superpowers", "evaluated_sha": "1"},
    {"id": "impeccable", "status": "trial", "repo": "https://github.com/pbakaus/impeccable", "evaluated_sha": "2"},
    {"id": "broken", "status": "active", "repo": "not-a-repo", "evaluated_sha": "3"},
    {"id": "compound", "status": "active", "repo": "https://github.com/EveryInc/compound-engineering-plugin", "evaluated_sha": "4"},
]}

def run_main(registry, tmp, fetch, env=None):
    reg = Path(tmp) / "registry.json"
    reg.write_text(json.dumps(registry), encoding="utf-8")
    out = Path(tmp) / "stars.json"
    stderr = io.StringIO()
    with mock.patch.dict(os.environ, env if env is not None else {}, clear=True):
        with contextlib.redirect_stderr(stderr):
            code = fs.main(["--registry", str(reg), "--out", str(out)], fetch=fetch)
    return code, out, stderr.getvalue()

class FetchStarsTests(unittest.TestCase):
    def test_fetches_active_entries_and_builds_api_urls(self):
        calls = []
        def fake(url, headers):
            calls.append((url, headers))
            return {"stargazers_count": 42}
        with tempfile.TemporaryDirectory() as tmp:
            code, out, stderr = run_main(REGISTRY, tmp, fake)
            self.assertEqual(code, 0)
            self.assertEqual(calls, [("https://api.github.com/repos/obra/superpowers", calls[0][1]),
                                      ("https://api.github.com/repos/EveryInc/compound-engineering-plugin", calls[1][1])])
            headers = calls[0][1]
            self.assertEqual(headers["Accept"], "application/vnd.github+json")
            self.assertEqual(headers["User-Agent"], "skillsradar-stars")
            self.assertEqual(headers["X-GitHub-Api-Version"], "2022-11-28")
            self.assertNotIn("Authorization", headers)
            data = json.loads(out.read_text(encoding="utf-8"))
            today = datetime.datetime.now(datetime.timezone.utc).date().isoformat()
            self.assertEqual(data, {"generated": today, "stars": {"superpowers": 42, "compound": 42}})
            self.assertIn("warning: broken: malformed repo", stderr)
            self.assertNotIn("impeccable", data["stars"])

    def test_sends_authorization_only_when_env_token_set(self):
        calls = []
        def fake(url, headers):
            calls.append(headers)
            return {"stargazers_count": 1}
        with tempfile.TemporaryDirectory() as tmp:
            code, _out, stderr = run_main({"entries": [REGISTRY["entries"][0]]}, tmp, fake,
                                          env={"GITHUB_TOKEN": "dummy"})
            self.assertEqual(code, 0)
            self.assertEqual(calls[0]["Authorization"], "Bearer dummy")
            self.assertNotIn("dummy", stderr)
            run_main({"entries": [REGISTRY["entries"][0]]}, tmp, fake, env={})
            self.assertNotIn("Authorization", calls[1])

    def test_partial_failure_warns_and_still_writes_others(self):
        def fake(url, headers):
            if "compound" in url:
                raise OSError("boom")
            return {"stargazers_count": 7}
        with tempfile.TemporaryDirectory() as tmp:
            code, out, stderr = run_main(REGISTRY, tmp, fake)
            self.assertEqual(code, 0)
            self.assertIn("warning: compound: fetch failed: boom", stderr)
            data = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(data["stars"], {"superpowers": 7})

    def test_invalid_stargazers_count_is_warned_and_skipped(self):
        def fake(url, headers):
            return {"stargazers_count": True if "superpowers" in url else -1}
        with tempfile.TemporaryDirectory() as tmp:
            code, out, stderr = run_main(REGISTRY, tmp, fake)
            self.assertEqual(code, 0)
            data = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(data["stars"], {})
            self.assertIn("warning: superpowers: invalid stargazers_count", stderr)

    def test_missing_or_invalid_registry_exits_1(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "stars.json"
            stderr = io.StringIO()
            with contextlib.redirect_stderr(stderr):
                code = fs.main(["--registry", str(Path(tmp) / "missing.json"), "--out", str(out)],
                               fetch=lambda url, headers: {"stargazers_count": 1})
            self.assertEqual(code, 1)
            self.assertIn("error:", stderr.getvalue())
            self.assertFalse(out.exists())
            for bad in ("not json", json.dumps({"entries": "nope"})):
                reg = Path(tmp) / "bad.json"
                reg.write_text(bad, encoding="utf-8")
                stderr = io.StringIO()
                with contextlib.redirect_stderr(stderr):
                    code = fs.main(["--registry", str(reg), "--out", str(out)],
                                   fetch=lambda url, headers: {"stargazers_count": 1})
                self.assertEqual(code, 1)
                self.assertIn("error:", stderr.getvalue())
                self.assertFalse(out.exists())
