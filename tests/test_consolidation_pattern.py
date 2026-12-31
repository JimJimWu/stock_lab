# -*- coding: utf-8 -*-
"""整理型態候選（箱形/上升・下降三角形）測試，純顯示試做。"""
import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pandas as pd

from signals import detect_consolidation_patterns


def make_df(closes, vols=None):
    vols = vols or [1000] * len(closes)
    return pd.DataFrame({
        "Open": closes,
        "High": [c * 1.002 for c in closes],
        "Low": [c * 0.998 for c in closes],
        "Close": closes,
        "Volume": vols,
    })


def interp(points):
    out = []
    for (i1, p1), (i2, p2) in zip(points, points[1:]):
        for i in range(i1, i2):
            out.append(p1 + (p2 - p1) * (i - i1) / (i2 - i1))
    out.append(points[-1][1])
    return out


class TestConsolidation(unittest.TestCase):
    def test_box_candidate(self):
        closes = interp([(0, 105), (6, 110), (12, 100), (18, 110), (24, 100),
                         (30, 110), (36, 100), (42, 106)])
        vols = [2000] * 20 + [800] * (len(closes) - 20)
        hits = detect_consolidation_patterns(make_df(closes, vols))
        assert hits and hits[0]["type"] == "BOX"
        assert hits[0]["status"] == "CANDIDATE_FORMING"
        assert "候選" in hits[0]["badge"]
        assert hits[0]["upper_touches"] >= 3 and hits[0]["lower_touches"] >= 3
        assert hits[0]["vol_shrink_ratio"] < 1

    def test_ascending_triangle_candidate(self):
        closes = interp([(0, 100), (6, 110), (12, 101), (18, 110), (24, 103),
                         (30, 110), (36, 105), (42, 108)])
        hits = detect_consolidation_patterns(make_df(closes))
        assert hits and hits[0]["type"] == "ASC_TRIANGLE", hits

    def test_descending_triangle_candidate(self):
        closes = interp([(0, 110), (6, 100), (12, 109), (18, 100), (24, 107),
                         (30, 100), (36, 105), (42, 102)])
        hits = detect_consolidation_patterns(make_df(closes))
        assert hits and hits[0]["type"] == "DESC_TRIANGLE", hits

    def test_uptrend_not_mislabeled(self):
        # 趨勢盤：高低點同步墊高，上下緣都陡升，不應標整理型態
        closes = interp([(0, 100), (6, 108), (12, 104), (18, 114), (24, 110),
                         (30, 120), (36, 116), (42, 126)])
        assert detect_consolidation_patterns(make_df(closes)) == []

    def test_downtrend_not_mislabeled(self):
        closes = interp([(0, 126), (6, 118), (12, 122), (18, 112), (24, 116),
                         (30, 106), (36, 110), (42, 100)])
        assert detect_consolidation_patterns(make_df(closes)) == []

    def test_insufficient_touches_not_labeled(self):
        # 只有 2 次碰上緣、2 次碰下緣，邊界證據不足不標
        closes = interp([(0, 105), (8, 110), (16, 100), (24, 110), (32, 100),
                         (38, 105)])
        assert detect_consolidation_patterns(make_df(closes)) == []

    def test_box_breakout_is_candidate_only(self):
        closes = interp([(0, 105), (6, 110), (12, 100), (18, 110), (24, 100),
                         (30, 110), (36, 100), (42, 106), (46, 113)])
        hits = detect_consolidation_patterns(make_df(closes))
        assert hits and hits[0]["type"] == "BOX", hits
        assert hits[0]["status"] == "CANDIDATE_BREAKOUT"
        assert "候選" in hits[0]["badge"] and "待確認" in hits[0]["badge"]

    def test_box_breakdown_is_candidate_only(self):
        # 與突破對稱：跌破前局部高點不應污染上緣擬合而漏標
        closes = interp([(0, 105), (6, 110), (12, 100), (18, 110), (24, 100),
                         (30, 110), (36, 100), (42, 104), (46, 97)])
        hits = detect_consolidation_patterns(make_df(closes))
        assert hits and hits[0]["type"] == "BOX", hits
        assert hits[0]["status"] == "CANDIDATE_BREAKDOWN"
        assert "候選" in hits[0]["badge"] and "待確認" in hits[0]["badge"]

    def test_box_breakdown_with_lower_highs(self):
        # 跌破前出現較低高點 108/105（常見形狀），不應搶走上緣邊界而漏標
        closes = interp([(0, 105), (6, 110), (12, 100), (18, 110), (24, 100),
                         (30, 110), (36, 100), (40, 108), (43, 102), (46, 105),
                         (50, 97)])
        hits = detect_consolidation_patterns(make_df(closes))
        assert hits and hits[0]["type"] == "BOX", hits
        assert hits[0]["status"] == "CANDIDATE_BREAKDOWN"
        assert abs(hits[0]["upper"] - 110.22) < 1.0

    def test_too_wide_range_not_labeled(self):
        # 上下緣 130/100 高度約 26%，屬大波動不標整理候選
        closes = interp([(0, 115), (6, 130), (12, 100), (18, 130), (24, 100),
                         (30, 130), (36, 100), (42, 115)])
        assert detect_consolidation_patterns(make_df(closes)) == []

    def test_insufficient_data(self):
        assert detect_consolidation_patterns(make_df([100] * 10)) == []
        assert detect_consolidation_patterns(None) == []


if __name__ == "__main__":
    unittest.main()
