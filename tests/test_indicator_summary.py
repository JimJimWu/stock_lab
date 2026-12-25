import pathlib, sys, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from signals import indicator_summary

def row(**kw):
    base = dict(DIF=1.0, DEA=0.5, K=50.0, D=45.0, RSI=55.0, MA5=105.0, MA10=102.0, MA20=100.0)
    base.update(kw); return base

class TestIndicatorSummary(unittest.TestCase):
    def test_no_signal(self):
        r = indicator_summary([row(MA5=101, MA10=102, MA20=100)] * 5)
        self.assertFalse(r["has_signal"])
        self.assertIn("近 3 日無新交叉", r["lines"][0])  # 不與偏多/偏空現況矛盾

    def test_macd_and_kd_cross(self):
        rows = [row(DIF=0.0, DEA=0.5, K=40, D=45), row(DIF=1.0, DEA=0.5, K=50, D=45)]
        r = indicator_summary(rows)
        self.assertTrue(any("MACD 近 3 日黃金交叉" in h for h in r["highlights"]))
        self.assertTrue(any("KD 近 3 日黃金交叉" in h for h in r["highlights"]))

    def test_overbought_overheat_bullish_ma(self):
        r = indicator_summary([row(K=85, D=80, RSI=82)])
        text = " ".join(r["highlights"])
        self.assertIn("KD 超買", text); self.assertIn("RSI 過熱", text); self.assertIn("多頭排列", text)

    def test_oversold_low_bearish_ma(self):
        r = indicator_summary([row(K=15, D=20, RSI=35, MA5=98, MA10=100, MA20=102)])
        text = " ".join(r["highlights"])
        self.assertIn("KD 超賣", text); self.assertIn("RSI 低檔", text); self.assertIn("空頭排列", text)

    def test_empty_and_bad_rows(self):
        for rows in ([], None, [{}], [row(RSI=float("nan"))]):
            r = indicator_summary(rows)
            self.assertFalse(r["has_signal"])

    def test_whipsaw_reports_latest_cross(self):
        rows = [row(DIF=0.0, DEA=0.5), row(DIF=1.0, DEA=0.5), row(DIF=0.0, DEA=0.5)]
        r = indicator_summary(rows)
        self.assertTrue(any("死亡交叉" in h for h in r["highlights"]))
        self.assertFalse(any("黃金交叉" in h for h in r["highlights"]))
        rows2 = [row(DIF=1.0, DEA=0.5), row(DIF=0.0, DEA=0.5), row(DIF=1.0, DEA=0.5)]
        r2 = indicator_summary(rows2)
        self.assertTrue(any("黃金交叉" in h for h in r2["highlights"]))

    def test_last_row_nan_is_insufficient(self):
        r = indicator_summary([row(K=85, D=80), row(RSI=float("nan"))])
        self.assertFalse(r["has_signal"])
        self.assertIn("資料不足", r["lines"][0])

    def test_kd_equal_wording(self):
        r = indicator_summary([row(K=50, D=50)])
        self.assertTrue(any("K 與 D 持平" in line for line in r["lines"]))

    def test_app_anchors(self):
        app = (pathlib.Path(__file__).resolve().parents[1] / "app.py").read_text()
        self.assertIn("指標重點摘要", app)
        self.assertIn("50%／50% 只是中性預設", app)
        self.assertIn("無即時掛單資料", app)
        # 彩色摘要整合原右下小卡：均線分色、金叉死叉分色，且右下重複小卡已移除
        self.assertIn("color:orange", app)
        self.assertIn("color:#60a5fa", app)
        self.assertIn("color:violet", app)
        self.assertIn("DIF 在 DEA 上（偏多）", app)
        self.assertIn("DIF 在 DEA 下（偏空）", app)
        self.assertEqual(app.count("<b>均線：</b>"), 1)  # 只剩左下彩色摘要，右下小卡已移除
        self.assertEqual(app.count("📌 指標重點摘要"), 2)  # 資料不足分支＋彩色卡標題

if __name__ == "__main__":
    unittest.main()
