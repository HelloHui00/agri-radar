"""Regression: daily page rendering must work for normal non-empty briefs."""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(__file__)), "scripts"))
import generate_pages as pages

BRIEF = """【科研】
1. **标题**。研究摘要。 [期刊](https://example.com/paper)
2. **另一标题**。方法说明。 [来源](https://example.com/other)

【产业界】
1. **卫星动态**。业务说明。 [企业](https://example.com/company)
"""


class DailyPageRegression(unittest.TestCase):
    def test_normal_brief_stats_and_content(self):
        result = pages.generate_index("2026-12-03", BRIEF)
        self.assertIn("今日精选 3 条", result)
        self.assertIn('class="stat-value">3<', result)
        self.assertIn("科研 2", result)
        self.assertIn('href="https://example.com/paper"', result)
        self.assertIn('href="assets/theme.css"', result)
        self.assertIn("fb-submit", result)

    def test_nonempty_archive_has_correct_relative_assets(self):
        result = pages.generate_index("2026-12-03", BRIEF, "../")
        self.assertIn('href="../assets/theme.css"', result)
        self.assertIn('href="../radar.html"', result)
        self.assertNotIn("fb-submit", result)

    def test_quiet_day_has_no_empty_stats_block(self):
        result = pages.generate_index("2026-12-03", "【科研】\n今日暂无核心刊新文。")
        self.assertNotIn("stats-bar", result)

    def test_archive_cards_are_links(self):
        result = pages.generate_archive_index(["2026-12-03"], {"2026-12-03": 3})
        self.assertIn('<a class="archive-day" href="2026-12-03.html">', result)
        self.assertIn('href="../assets/theme.css"', result)


if __name__ == "__main__":
    unittest.main()
