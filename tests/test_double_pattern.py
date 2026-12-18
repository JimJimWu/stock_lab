# -*- coding: utf-8 -*-
"""雙重頂/雙重底型態偵測測試（純顯示輔助）。"""
import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pandas as pd

from signals import detect_double_pattern, detect_double_patterns


def make_df(closes, vols=None):
    vols = vols or [1000] * len(closes)
    return pd.DataFrame({
        "Open": closes,
        "High": [c * 1.005 for c in closes],
        "Low": [c * 0.995 for c in closes],
        "Close": closes,
        "Volume": vols,
    })


def interp(points):
    """points: [(index, price)] 線性插值成完整序列。"""
    out = []
    for (i1, p1), (i2, p2) in zip(points, points[1:]):
        for i in range(i1, i2):
            out.append(p1 + (p2 - p1) * (i - i1) / (i2 - i1))
    out.append(points[-1][1])
    return out



class TestDoublePattern(unittest.TestCase):
    def test_w_bottom_confirmed(self):
        # 前段下跌 120->100，雙底 100/101，頸線約 110，現價 112 突破
        closes = interp([(0, 120), (15, 100), (25, 110), (35, 101), (45, 112)])
        vols = [2000] * 20 + [800] * (len(closes) - 20)
        vols[-1] = 2000
        hits = detect_double_patterns(make_df(closes, vols))
        w = [h for h in hits if h["type"] == "W_BOTTOM"]
        assert w and w[0]["status"] == "CONFIRMED"
        assert w[0]["target"] > w[0]["neckline"]


    def test_m_top_confirmed(self):
        closes = interp([(0, 80), (15, 100), (25, 90), (35, 99), (45, 88)])
        vols = [2000] * 20 + [800] * (len(closes) - 20)
        hits = detect_double_patterns(make_df(closes, vols))
        m = [h for h in hits if h["type"] == "M_TOP"]
        assert m and m[0]["status"] == "CONFIRMED"
        assert m[0]["target"] < m[0]["neckline"]


    def test_platform_no_pattern(self):
        closes = [100 + (0.3 if i % 2 else -0.3) for i in range(50)]
        assert detect_double_patterns(make_df(closes)) == []


    def test_w_bottom_without_prior_decline_rejected(self):
        # 無前段跌勢的雙底（平盤後小凹）不報 W底
        closes = interp([(0, 101), (15, 100), (25, 110), (35, 101), (45, 112)])
        hits = detect_double_patterns(make_df(closes))
        assert not [h for h in hits if h["type"] == "W_BOTTOM"]


    def test_w_bottom_no_volume_breakout_is_forming(self):
        closes = interp([(0, 120), (15, 100), (25, 110), (35, 101), (45, 112)])
        vols = [2000] * 20 + [800] * (len(closes) - 20)
        hits = detect_double_patterns(make_df(closes, vols))
        w = [h for h in hits if h["type"] == "W_BOTTOM"]
        assert w and w[0]["status"] == "FORMING"

    def test_insufficient_data(self):
        assert detect_double_patterns(make_df([100] * 10)) == []
        assert detect_double_pattern(None) is None


if __name__ == "__main__":
    unittest.main()
