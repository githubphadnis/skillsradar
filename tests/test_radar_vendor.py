import hashlib
import json
import unittest
from pathlib import Path
from tools import radar

ROOT = Path(__file__).resolve().parents[1]
PUBLIC_FIELDS = {"id", "status", "repo", "evaluated_sha"}
SOURCE_COMMIT = "0c5fa39fee123eaefa28ad07ae6548cba5027b9a"


class RadarVendorTests(unittest.TestCase):
    def test_provenance_pins_vendored_sha256_and_source_commit(self):
        prov = (ROOT / "tools/PROVENANCE.md").read_text(encoding="utf-8")
        digest = hashlib.sha256((ROOT / "tools/radar.py").read_bytes()).hexdigest()
        self.assertIn(f"sha256: {digest}", prov)
        self.assertIn(SOURCE_COMMIT, prov)

    def test_scoring_defaults_and_exit_codes_intact(self):
        args = radar.build_parser().parse_args([])
        self.assertEqual((args.min_stars, args.since_days, args.limit, args.sources),
                         (15, 180, 25, "all"))
        self.assertFalse(hasattr(args, "enrich"))
        self.assertFalse(args.no_watch)
        with self.assertRaises(SystemExit) as cm:
            radar.build_parser().parse_args(["--enrich", "5"])
        self.assertEqual(cm.exception.code, 2)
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

    def test_gitattributes_keeps_radar_bytes_exact(self):
        attrs = (ROOT / ".gitattributes").read_text(encoding="utf-8")
        self.assertIn("tools/radar.py -text", attrs)
