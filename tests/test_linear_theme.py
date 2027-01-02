"""Linear 主題錨點（純顯示）：config 色票 + app.py CSS 變數 + 漲跌色保留。

來源：VoltAgent/awesome-design-md design-md/linear.app/DESIGN.md（MIT）。
CI 只裝 pandas/numpy，本檔只用標準函式庫、只讀文字，不 import app。
"""
import pathlib
import tomllib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
CONFIG = tomllib.loads(
    (ROOT / ".streamlit" / "config.toml").read_text(encoding="utf-8"))
APP = (ROOT / "app.py").read_text(encoding="utf-8")


def _contrast(fg, bg):
    def lum(hex_color):
        h = hex_color.lstrip("#")
        rgb = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
        rgb = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
               for c in rgb]
        return 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]

    hi, lo = sorted((lum(fg), lum(bg)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


class LinearConfigTest(unittest.TestCase):
    def test_theme_colors_match_design_md(self):
        theme = CONFIG["theme"]
        self.assertEqual(theme["base"], "dark")
        self.assertEqual(theme["primaryColor"], "#5e6ad2")   # primary
        self.assertEqual(theme["backgroundColor"], "#010102")  # canvas
        self.assertEqual(theme["secondaryBackgroundColor"], "#0f1011")  # surface-1
        self.assertEqual(theme["textColor"], "#f7f8f8")      # ink


class LinearCssTest(unittest.TestCase):
    def test_css_variables(self):
        for token in ("--linear-canvas: #010102",
                      "--linear-surface-1: #0f1011",
                      "--linear-surface-2: #141516",
                      "--linear-hairline: #23252a",
                      "--linear-hairline-strong: #34343a",
                      "--linear-ink: #f7f8f8",
                      "--linear-ink-muted: #d0d6e0",
                      "--linear-primary: #5e6ad2",
                      "--linear-primary-hover: #828fff",
                      "--linear-primary-focus: #5e69d1"):
            self.assertIn(token, APP)

    def test_sidebar_and_cards_and_mobile(self):
        self.assertIn('[data-testid="stSidebarCollapsedControl"]', APP)
        self.assertIn('[data-testid="stExpander"] details', APP)
        self.assertIn('[data-testid="stMetric"]', APP)
        self.assertIn('[data-testid="stDataFrame"]', APP)
        self.assertIn("@media (max-width: 640px)", APP)
        self.assertIn("border-radius: 12px", APP)  # rounded.lg 卡片
        self.assertIn("border-radius: 8px", APP)   # rounded.md 按鈕/輸入

    def test_up_down_semantic_colors_preserved(self):
        # CSS 變數錨點 + 既有 inline 漲跌色（紅漲綠跌）不可被主題吃掉
        self.assertIn("--stock-up: #f87171", APP)
        self.assertIn("--stock-down: #4ade80", APP)
        self.assertIn('"#f87171" if diff > 0', APP)
        self.assertIn("increasing=dict(fillcolor='#ff3b5c'", APP)
        self.assertIn("decreasing=dict(fillcolor='#00e676'", APP)


class ContrastTest(unittest.TestCase):
    def test_text_and_semantic_contrast(self):
        self.assertGreater(_contrast("#f7f8f8", "#010102"), 12)   # ink/canvas
        self.assertGreater(_contrast("#d0d6e0", "#0f1011"), 7)    # muted/surface-1
        self.assertGreater(_contrast("#ffffff", "#5e6ad2"), 4.5)  # 主按鈕白字
        self.assertGreater(_contrast("#828fff", "#010102"), 4.5)  # 連結 hover 色
        self.assertGreater(_contrast("#ffffff", "#525fd0"), 4.5)  # 主按鈕 hover 白字
        self.assertGreater(_contrast("#f87171", "#0f1011"), 4.5)  # 漲（紅）
        self.assertGreater(_contrast("#4ade80", "#0f1011"), 4.5)  # 跌（綠）


class NoLegacySlateTest(unittest.TestCase):
    def test_old_slate_and_sky_accent_removed(self):
        for old in ("#1e293b", "#334155", "#cbd5e1", "#e2e8f0", "#38bdf8"):
            self.assertNotIn(old, APP.lower())
        self.assertIn("--linear-primary-hover-bg: #525fd0", APP)

    def test_no_gradient_or_blue_title_residue(self):
        # Linear 原則：層次靠 surface 階梯＋hairline，不靠漸層／陰影
        self.assertNotIn("linear-gradient", APP)
        for old in ("#1e3a8a", "#111827", "rgba(59, 130, 246"):
            self.assertNotIn(old, APP)
        # 側欄標題改平面 surface-1＋hairline＋ink
        self.assertIn(
            'background: #0f1011; padding: 20px; border-radius: 12px; '
            'border: 1px solid #23252a; text-align: center;', APP)


if __name__ == "__main__":
    unittest.main()
