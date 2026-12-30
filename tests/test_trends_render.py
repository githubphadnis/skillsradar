import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"


class TrendArrowRenderTests(unittest.TestCase):
    def setUp(self):
        self.js = (DOCS / "assets/app.js").read_text(encoding="utf-8")
        self.html = (DOCS / "index.html").read_text(encoding="utf-8")
        self.css = (DOCS / "assets/styles.css").read_text(encoding="utf-8")

    def test_trend_views_cover_up_flat_down_with_glyph_and_accessible_label(self):
        expected = {
            "up": ("↑", "trending up", "trend-up"),
            "flat": ("→", "trending flat", "trend-flat"),
            "down": ("↓", "trending down", "trend-down"),
        }
        for key, (glyph, label, css_class) in expected.items():
            pattern = (
                rf'{key}:\s*\{{\s*glyph:\s*"{re.escape(glyph)}",\s*'
                rf'label:\s*"{re.escape(label)}",\s*className:\s*"{re.escape(css_class)}"\s*\}}'
            )
            self.assertRegex(self.js, pattern)

    def test_unknown_trend_falls_back_to_flat(self):
        self.assertIn("Object.prototype.hasOwnProperty.call(TREND_VIEWS, trend)", self.js)
        self.assertIn(": TREND_VIEWS.flat", self.js)

    def test_trend_cell_is_rendered_with_role_img_aria_label_and_title(self):
        render = self.js[self.js.index("function renderCandidates(site)"):self.js.index("function renderStatic(site)")]
        self.assertIn("trendView(cand.trend)", render)
        self.assertIn('"candidate-trend " + trend.className', render)
        self.assertIn('trendCell.setAttribute("role", "img")', render)
        self.assertIn('trendCell.setAttribute("aria-label", trend.label)', render)
        self.assertIn('trendCell.setAttribute("title", trend.label)', render)
        self.assertIn("item.appendChild(trendCell)", render)

    def test_trend_column_header_and_legend_present_in_markup(self):
        self.assertIn("<span>Trend</span>", self.html)
        self.assertIn("down vs previous snapshot", self.html)
        self.assertIn("up · ", self.html)
        self.assertIn("flat · ", self.html)
        for css_class in ('class="trend-up"', 'class="trend-flat"', 'class="trend-down"'):
            self.assertIn(css_class, self.html)

    def test_trend_colours_are_defined_with_distinct_semantic_tokens(self):
        self.assertRegex(self.css, r"\.trend-up\s*\{\s*color:\s*var\(--good\);")
        self.assertRegex(self.css, r"\.trend-flat\s*\{\s*color:\s*var\(--warn\);")
        self.assertRegex(self.css, r"\.trend-down\s*\{\s*color:\s*var\(--bad\);")
        self.assertRegex(self.css, r"--good:\s*#0B6B3A")
        self.assertRegex(self.css, r"--warn:\s*#7A5200")
        self.assertRegex(self.css, r"--bad:\s*#B3261E")

    def test_trend_survives_filtering_sorting_and_pagination(self):
        filter_fn = self.js[self.js.index("function filterCandidates"):self.js.index("function paginateCandidates")]
        self.assertIn("const visible = list.filter((cand) => {", filter_fn)
        self.assertIn("return visible;", filter_fn)
        render = self.js[self.js.index("function renderCandidates(site)"):self.js.index("function renderStatic(site)")]
        self.assertIn("paged.items.forEach((cand, index) => {", render)
        self.assertIn("cand.trend", render)

    def test_adopted_trends_and_sparkline_code_removed(self):
        for gone in ("renderAdopted", "renderTrends", "renderSparkline", "createElementNS",
                     "polyline", "spark-svg", "trend-card", "trends-list", "adopted-strip",
                     "badgeFor", "clean_runs"):
            self.assertNotIn(gone, self.js)
        for gone in ("sparkline", "Sparkline", "adopted-strip", "trends-list"):
            self.assertNotIn(gone, self.html)
        self.assertIsNone(re.search(r"<svg", self.html))
        self.assertNotIn(".spark-svg", self.css)
        self.assertNotIn(".trend-card", self.css)

    def test_no_chart_library_or_animation_dependency(self):
        for lib in ("chart.js", "chart.min", "d3", "plotly", "highcharts"):
            self.assertNotIn(lib, self.js.lower())
        self.assertNotIn("requestAnimationFrame", self.js)
        self.assertNotIn("setInterval", self.js)
        self.assertIn("prefers-reduced-motion", self.css)


if __name__ == "__main__":
    unittest.main()
