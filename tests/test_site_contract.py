import html as html_lib
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
IDS = ["manifesto", "last-generated", "status-notice", "candidates", "search",
       "filter-opencode", "filter-licence", "filter-show-blocked", "filter-hide-flagged", "sort",
       "candidate-count", "candidate-list", "pagination", "page-prev", "page-info",
       "page-next", "how-we-score", "thresholds-line", "query-list", "credits"]

MANIFESTO_STRIKE = (
    "world peace, famine & hunger, ugly people, and I want to thank my plastic "
    "surgeon for helping me get this far in life and one day I hope to be able "
    "to make a difference"
)
MANIFESTO_COPY = (
    "This site is the result of having watched a gazillion videos and read hundreds "
    "(ok maybe tens) of articles about this or that skill which promises to solve all "
    "the problems (" + MANIFESTO_STRIKE + " ... shit!! wrong agent window!! ...) and "
    "then not being able to find it when needed or not remembering the name. If "
    "someone else wrote bad shit and you decided to use it, don’t shoot me!"
)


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

    def test_adopted_trends_and_how_to_adopt_removed(self):
        for i in ("adopted", "adopted-strip", "trends", "trends-list", "how-to-adopt"):
            self.assertNotIn(f'id="{i}"', self.html)
        for text in ("Adopted packs", "How to adopt", "Weekly trends", "Trending"):
            self.assertNotIn(text, self.html)
        for needle in ("renderAdopted", "renderTrends", "adopted-strip", "trends-list"):
            self.assertNotIn(needle, self.js)
        for href in ('href="#adopted"', 'href="#trends"', 'href="#how-to-adopt"'):
            self.assertNotIn(href, self.html)

    def test_nav_links_only_visible_sections(self):
        links = re.findall(r'<nav class="top"[^>]*>(.*?)</nav>', self.html, re.DOTALL)
        self.assertEqual(len(links), 1)
        hrefs = re.findall(r'href="([^"]+)"', links[0])
        self.assertEqual(hrefs, ["#candidates", "#how-we-score", "#credits"])
        labels = [html_lib.unescape(t).strip() for t in re.findall(r">([^<]+)</a>", links[0])]
        self.assertEqual(labels, ["Skills", "How we score", "Credits"])

    def test_skills_heading_column_and_labels_renamed(self):
        self.assertIn('id="candidates-heading">Skills</h2>', self.html)
        self.assertIn("<span>Skill</span>", self.html)
        self.assertIn('aria-label="Ranked skills"', self.html)
        self.assertNotIn("Candidates", self.html)
        self.assertNotIn("CANDIDATE", self.html)
        self.assertIn('Skip to skills', self.html)

    def test_manifesto_copy_is_verbatim_with_del_markup(self):
        self.assertIn(">Built for developers<", self.html)
        match = re.search(r'<p class="manifesto-body">(.*?)</p>', self.html, re.DOTALL)
        self.assertIsNotNone(match)
        raw = match.group(1)
        self.assertIn(f"<del>{MANIFESTO_STRIKE.replace('&', '&amp;')}</del>", raw)
        plain = html_lib.unescape(re.sub(r"<[^>]+>", "", raw))
        self.assertEqual(plain, MANIFESTO_COPY)

    def test_manifesto_sits_after_skills_list_and_before_footer_details(self):
        indexes = [self.html.index(needle) for needle in (
            'id="candidate-list"', 'id="pagination"', 'id="manifesto"',
            "</main>", '<details id="how-we-score"', 'id="credits"')]
        self.assertEqual(indexes, sorted(indexes))

    def test_no_marker_highlights_or_yellow_backgrounds(self):
        self.assertNotIn("<mark", self.html)
        self.assertNotIn("h1-mark", self.html)
        self.assertNotIn("h1-mark", self.css)
        self.assertNotIn(".marker", self.css)
        self.assertNotRegex(self.css, r"background[^;}]*(?:var\(--marker\)|#FFE44D|#ffe44d)")
        self.assertNotRegex(self.css, r"\.manifesto h2\s*\{[^}]*background\s*:")
        self.assertIn(".h1-ink { color: var(--text); }", self.css)
        self.assertIn('<span class="h1-ink">Skills</span>', self.html)

    def test_removed_topbar_meta_and_section_note_absent(self):
        for removed in (
            "Daily index", "DAILY INDEX", "topmeta",
            "Ranked daily from public repository signals",
            "Filters run in your browser", "section-note",
            "Broadside Index · Segoe / Georgia / Consolas",
        ):
            self.assertNotIn(removed, self.html)
        for removed in (".topmeta", ".section-note", ".footer-bar .meta"):
            self.assertNotIn(removed, self.css)

    def test_scoring_and_credits_are_collapsed_details_in_footer(self):
        footer = self.html[self.html.index("<footer"):]
        self.assertIn('<details id="how-we-score" class="fold">', footer)
        self.assertIn('<details id="credits" class="fold">', footer)
        self.assertIn("<summary>How we score</summary>", footer)
        self.assertIn("<summary>Credits</summary>", footer)
        score_block = footer[footer.index('id="how-we-score"'):footer.index('id="credits"')]
        for needle in ('id="thresholds-line"', 'id="query-list"', "score-table", "Honest limits"):
            self.assertIn(needle, score_block)
        credits_block = footer[footer.index('id="credits"'):]
        for needle in ("CREDITS.md", "Built with the OC Baseline framework", "MIT"):
            self.assertIn(needle, credits_block)
        self.assertIn("Skills Radar · MIT", footer)

    def test_how_we_score_describes_v2_gates_signals_and_non_scoring_facets(self):
        score_block = self.html[self.html.index('id="how-we-score"'):self.html.index('id="credits"')]
        for old in (
            "+30 / +5 / 0", "+20 / +15 / +10 / +5", "skill terms +10",
            "SKILL.md enrich", "+15 / −10", "+15 / +5", "+10 / +7 / +4",
            "Stack-agnostic +10", "Registry overlap", "−10 each",
        ):
            self.assertNotIn(old, score_block)
        for new in (
            "verified SKILL.md", "Permissive allowlist", "MPL-2.0", "LGPL-*",
            "CC-BY-SA-*", "licence review", "blocked", "Registry gate",
            "max 75", "SKILL.md verified", "+35", "+20 / +12 / +6",
            "+10 / +5", "Multi-skill depth", "OpenCode mention is a filter only",
            "stack scope is a tag only", "pushed date", "same scoring version",
            "triage", "Missing metadata",
        ):
            self.assertIn(new, score_block)
        for old in ("Stack-agnostic", "Registry overlap", "stack-agnostic"):
            self.assertNotIn(old, self.html)

    def test_blocked_licence_toggle_defaults_unchecked_and_filters_and_badges(self):
        self.assertIn(
            '<label for="filter-show-blocked"><input id="filter-show-blocked" type="checkbox"> '
            "Show blocked licences</label>",
            self.html,
        )
        self.assertNotRegex(self.html, r'id="filter-show-blocked"[^>]*\bchecked\b')
        self.assertIn("showBlocked: false", self.js)
        filter_fn = self.js[
            self.js.index("function filterCandidates"):self.js.index("function paginateCandidates")
        ]
        self.assertIn('if (!showBlocked && cand.licence_status === "blocked") return false;', filter_fn)
        read_fn = self.js[
            self.js.index("function readFilterState()"):self.js.index("function wireFilters()")
        ]
        self.assertIn('"filter-show-blocked"', read_fn)
        wire_fn = self.js[
            self.js.index("function wireFilters()"):self.js.index("function wirePagination()")
        ]
        self.assertIn('"filter-show-blocked"', wire_fn)
        self.assertIn('"licence review"', self.js)
        self.assertIn('"licence blocked"', self.js)
        self.assertIn("gate-badge", self.js)
        for css_class in (".gate-badge", ".gate-review", ".gate-blocked"):
            self.assertIn(css_class, self.css)

    def test_thresholds_line_renders_enrich_value(self):
        render = self.js[
            self.js.index("function renderStatic(site)"):self.js.index("function readFilterState()")
        ]
        self.assertIn('parts.push("enrich " + thresholds.enrich)', render)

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
        self.assertIn("style-src 'self'", policy)

    def test_no_external_resources_or_libraries(self):
        self.assertIsNone(re.search(r'(?:src|href)="https?://', self.html))
        self.assertNotIn("@import", self.css)
        self.assertNotIn("http", self.css.replace("http-equiv", ""))
        urls = re.findall(r"https?://[^\s\"'`]+", self.js)
        self.assertEqual({u for u in urls if not u.startswith("https://github.com/")}, set())

    def test_app_js_uses_relative_data_url_and_safe_links(self):
        self.assertIn('"data/radar.json"', self.js)
        self.assertIn("https://github.com/", self.js)
        self.assertIn("safeRepoUrl", self.js)
        self.assertNotIn('href="/', self.html)

    def test_app_js_handles_missing_or_malformed_data(self):
        self.assertIn('DATA_UNAVAILABLE_MESSAGE = "Radar data unavailable"', self.js)
        self.assertIn(".catch(", self.js)
        self.assertIn("status-notice", self.js)
        self.assertIn("last-generated", self.js)
        self.assertIn("if (!site || !Array.isArray(site.candidates))", self.js)
        self.assertNotIn("site.adopted", self.js)

    def test_stale_v1_data_shows_accessible_notice_and_v2_stays_quiet(self):
        self.assertIn('STALE_DATA_MESSAGE = "Showing data from the previous scoring run. '
                      'The v2 scoring refresh arrives after the next daily radar run."', self.js)
        stale_check = self.js[self.js.index("function renderStatic(site)"):self.js.index("function readFilterState()")]
        self.assertIn("site.scoring_version !== 2", stale_check)
        self.assertIn("showNotice(", stale_check)
        self.assertIn("STALE_DATA_MESSAGE", stale_check)
        self.assertIn('<div id="status-notice" class="status-notice" role="status" aria-live="polite" hidden></div>',
                      self.html)

    def test_public_notice_never_renders_raw_data_warnings(self):
        self.assertNotIn("Data warnings:", self.js)
        render = self.js[
            self.js.index("function renderStatic(site)"):self.js.index("function readFilterState()")
        ]
        self.assertNotIn("site.warnings", render)
        self.assertNotIn("warnings.join", render)

    def test_hash_decode_guarded_and_fetch_failure_clears_loading_state(self):
        fn = self.js[self.js.index("function openTargetDetails()"):]
        fn = fn[:fn.index("\n}")]
        self.assertIn("try {", fn)
        self.assertLess(fn.index("try {"), fn.index("decodeURIComponent(location.hash"))
        self.assertIn("} catch {", fn)
        catch = self.js[self.js.index(".catch("):]
        self.assertIn('generated.textContent = "Data unavailable"', catch)
        self.assertIn("showNotice(DATA_UNAVAILABLE_MESSAGE)", catch)

    def test_content_sections_present(self):
        for text in ("Skills Radar", "Built for developers", "How we score", "Credits",
                     "Built with the OC Baseline framework", "MIT", "wrong agent window"):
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
        self.assertIn('No skills match these filters.', self.js)

    def test_favicon_link_and_file(self):
        self.assertIn('<link rel="icon" type="image/svg+xml" href="favicon.svg">', self.html)
        favicon = DOCS / "favicon.svg"
        self.assertTrue(favicon.exists())
        text = favicon.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("<svg"))
        self.assertLess(len(text.encode("utf-8")), 1024)

    def test_skip_link_landmarks_and_responsive_breakpoints(self):
        self.assertIn('class="skip-link" href="#candidates"', self.html)
        for landmark in ("<header", "<nav", "<main", "<footer", "<details"):
            self.assertIn(landmark, self.html)
        self.assertIn("aria-live", self.html)
        self.assertIn('id="candidate-count" class="result-count" aria-live="polite"', self.html)
        self.assertIn("@media (max-width: 720px)", self.css)
        self.assertIn("@media (max-width: 480px)", self.css)
        self.assertIn(":focus-visible", self.css)
