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
