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
        allowed = {"http://www.w3.org/2000/svg"}  # XML namespace identifier, not a network resource
        self.assertEqual({u for u in urls if not u.startswith("https://github.com/") and u not in allowed}, set())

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

    def test_flag_points_use_warning_colour(self):
        # penalty points inside a warning flag must not inherit the green chip-points colour
        self.assertIn(".flag .chip-points { color: var(--warn-ink); }", self.css)

    def test_pagination_controls_and_functions_present(self):
        for i in ("pagination", "page-prev", "page-info", "page-next"):
            self.assertIn(f'id="{i}"', self.html)
        self.assertIn('id="page-prev" type="button"', self.html)
        self.assertIn('id="page-next" type="button"', self.html)
        self.assertIn("PAGE_SIZE = 25", self.js)
        self.assertIn("function paginateCandidates(list, page)", self.js)
        self.assertIn("function updatePagination(result)", self.js)
        self.assertIn('No candidates match these filters.', self.js)

    def test_favicon_link_and_file(self):
        self.assertIn('<link rel="icon" type="image/svg+xml" href="favicon.svg">', self.html)
        favicon = DOCS / "favicon.svg"
        self.assertTrue(favicon.exists())
        text = favicon.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("<svg"))
        self.assertLess(len(text.encode("utf-8")), 1024)
