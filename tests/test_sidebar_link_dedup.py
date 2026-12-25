"""外部連結去重回歸測試：只在主卡下方一處，側欄不再重複。"""
import os
import pathlib
import sys
import types
import unittest

# CI 只裝 pandas/numpy，finmind_data 會 import requests，先 stub（同 test_finmind_data 慣例）
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.modules.setdefault("requests", types.ModuleType("requests"))

from finmind_data import build_search_links  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = (ROOT / "app.py").read_text(encoding="utf-8")


class SidebarLinkDedupTest(unittest.TestCase):
    def test_sidebar_external_section_removed(self):
        self.assertNotIn("外部戰情資料庫", APP)
        self.assertNotIn("外部情資鏈結", APP)

    def test_links_unique_and_complete(self):
        links = build_search_links("2330", "台積電")
        urls = [u for _, u in links]
        self.assertEqual(len(urls), len(set(urls)), "外部連結不可重複")
        joined = " ".join(urls)
        # 原側欄獨有連結必須保留在主卡，不可因去重遺失功能
        self.assertIn("StockDetail.asp?STOCK_ID=2330", joined)      # 財務報表
        self.assertIn("ShowMarginChart.asp?STOCK_ID=2330", joined)  # 融資融券
        self.assertIn("ShowBuySaleChart.asp?STOCK_ID=2330", joined)  # 法人
        self.assertIn("tw.stock.yahoo.com/quote/2330", joined)
        labels = [label for label, _ in links]
        self.assertEqual(len(labels), 6)
        for needle in ("Google 新聞", "Google 搜尋", "Goodinfo 法人",
                       "Yahoo 股市", "財務報表", "融資融券"):
            self.assertTrue(any(needle in label for label in labels), needle)

    def test_links_rendered_once_in_rows_of_three(self):
        self.assertEqual(APP.count("build_search_links(clean_sid, display_name)"), 1)
        self.assertIn("range(0, len(_links), 3)", APP)



class LayoutOptimizationTest(unittest.TestCase):
    def test_macro_collapsed_unless_danger(self):
        self.assertIn('expanded=(status == "DANGER")', APP)
        self.assertIn("_macro_title", APP)

    def test_push_console_collapsed(self):
        self.assertIn('st.expander("📡 戰情推播控制台（手動測試／全體掃描，點擊展開）", expanded=False)', APP)

    def test_section_title_not_duplicated(self):
        self.assertNotIn("量能流向、基本面毛利與實戰決策", APP)
        self.assertIn("量能流向與基本面（毛利・法人・營收）", APP)

if __name__ == "__main__":
    unittest.main()
