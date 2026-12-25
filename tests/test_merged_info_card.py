"""每日資訊與三大法人合併一卡：防兩卡重複講法人合計（顯示層回歸測試）。

app.py 需 Streamlit 環境才能 import，故以原始碼檢查合併結構；
CI 只裝 pandas/numpy，本檔不 import app。
"""
import pathlib
import unittest

APP = pathlib.Path(__file__).resolve().parent.parent / "app.py"


class MergedInfoCardTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.src = APP.read_text(encoding="utf-8")
        start = cls.src.index("每日自動資訊＋🏦 三大法人買賣超合併一卡")
        end = cls.src.index("_links = build_search_links(clean_sid, display_name)", start)
        cls.block = cls.src[start:end]

    def test_single_card_call(self):
        self.assertEqual(self.block.count("custom_diagnostic_card("), 1)

    def test_no_duplicate_institutional_summary_line(self):
        # 舊每日卡的精簡重複行不得再出現
        self.assertNotIn("三大法人（{_s['date']}）：合計", self.block)
        # 合計只講一次（詳細版，含近 N 日累計）
        self.assertEqual(self.block.count("🧮 三大法人合計"), 1)

    def test_all_unique_content_kept(self):
        for needle in ("💹 價格變化", "🌍 外資", "🏛️ 投信", "🏢 自營商",
                       "foreign_5d_lots", "trust_5d_lots", "dealer_5d_lots",
                       "total_5d_lots", "🧾 月營收", "暫時取不到"):
            self.assertIn(needle, self.block)

    def test_neutral_color_and_title_dates(self):
        # 合併卡中性色；標題同時標今日（價格/營收）與法人資料日期
        self.assertIn('custom_diagnostic_card(_card_title, "\\n".join(_lines), "info")',
                      self.block)
        self.assertIn("每日自動資訊（{today_tw().isoformat()}）・🏦 三大法人買賣超",
                      self.block)
        self.assertIn("FinMind・{_s['date']}", self.block)

    def test_links_stay_below_card(self):
        after = self.src[self.src.index("_links = build_search_links(clean_sid, display_name)"):]
        self.assertIn("st.columns(3)", after[:400])

    def test_failure_paths_still_in_card(self):
        # 法人/營收取不到時仍在同一張卡提示，不另開卡、不中斷
        self.assertIn("_fm.get('error'", self.block)
        self.assertIn("_rev.get('error'", self.block)


if __name__ == "__main__":
    unittest.main()
