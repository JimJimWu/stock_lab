"""萃萃 UI 清單打包修（純顯示）：標籤列純函式 + app 版面錨點。

CI 只裝 pandas/numpy，本檔只 import signals（零第三方依賴）。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from signals import indicator_summary, signal_tags

APP = (pathlib.Path(__file__).resolve().parents[1] / "app.py").read_text(encoding="utf-8")


class SignalTagsTest(unittest.TestCase):
    def test_bullish_tags(self):
        tags = signal_tags(110, 108, 105, 100, 1.0, 0.5, 60.04, 55.0, 55.26, 1.3, 100)
        self.assertEqual([t["label"] for t in tags],
                         ["趨勢", "MACD", "KD", "RSI", "量能", "支撐"])
        self.assertIn("多頭排列", tags[0]["value"])
        self.assertIn("偏多", tags[1]["value"])
        self.assertIn("55.3", tags[3]["value"])  # RSI 1 位小數
        self.assertIn("量增", tags[4]["value"])  # 1.3x 未達橫幅爆量門檻 1.5
        self.assertIn("守住", tags[5]["value"])

    def test_bearish_and_missing(self):
        tags = signal_tags(90, 92, 95, 100, 0.1, 0.5, 15, 20, 35, 0.5, 100)
        self.assertIn("空頭排列", tags[0]["value"])
        self.assertIn("失守", tags[5]["value"])
        tags = signal_tags(None, None, None, None, None, None, None, None,
                           float("nan"), None, None)
        self.assertTrue(all(t["value"] == "—" for t in tags))

    def test_no_cross_wording_not_contradictory(self):
        row = dict(DIF=1.0, DEA=0.5, K=50.0, D=45.0, RSI=55.26,
                   MA5=101, MA10=102, MA20=100)
        r = indicator_summary([row] * 5)
        self.assertIn("近 3 日無新交叉", r["lines"][0])
        self.assertIn("偏多", r["lines"][1])  # 現況仍如實顯示
        self.assertIn("55.3", " ".join(r["lines"]))


class LayoutAnchorTest(unittest.TestCase):
    def test_no_click_to_expand_wording(self):
        self.assertNotIn("點擊展開", APP)

    def test_watchlist_table_and_separate_remove(self):
        self.assertIn("自選清單｜共", APP)
        self.assertIn("watchlist_filter", APP)
        self.assertIn("管理自選股｜移除目前標的", APP)
        self.assertIn("掃描結果", APP)

    def test_banner_tags_and_order_book_label(self):
        self.assertIn("signal_tags(current_price", APP)
        self.assertIn("—（無即時資料）", APP)

    def test_volume_threshold_boundary(self):
        for ratio, word in ((1.5, "量增"), (1.51, "爆量"), (0.69, "量縮")):
            tags = signal_tags(110, 108, 105, 100, 1, 0.5, 60, 55, 55, ratio, 100)
            self.assertIn(word, tags[4]["value"])

    def test_rsi_one_decimal_everywhere(self):
        auto = (pathlib.Path(__file__).resolve().parents[1] / "auto_scan.py").read_text(encoding="utf-8")
        self.assertIn("round(last['RSI'], 1)", auto)
        self.assertNotIn("round(last['RSI'], 2)", auto)
        self.assertNotIn("round(last['RSI'], 2)", APP)

    def test_daily_card_table(self):
        self.assertIn("text-align:right", APP)
        self.assertIn("法人資料日", APP)


if __name__ == "__main__":
    unittest.main()
