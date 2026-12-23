# -*- coding: utf-8 -*-
"""圓弧頂/圓弧底型態偵測測試（純顯示輔助）。"""
import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pandas as pd

from signals import detect_double_patterns, detect_rounded_patterns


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
    out = []
    for (i1, p1), (i2, p2) in zip(points, points[1:]):
        for i in range(i1, i2):
            out.append(p1 + (p2 - p1) * (i - i1) / (i2 - i1))
    out.append(points[-1][1])
    return out


def rounded_bottom_closes():
    # 前段下跌 130->115，拋物線碗形 115->100->115，現價 118 突破
    closes = [130 - 15 * i / 20 for i in range(20)]
    closes += [100 + 15 * ((i - 30) / 30) ** 2 for i in range(61)]
    closes.append(118)
    return closes


def arc_vols(burst=True):
    vols = [2000] * 25 + [700] * 50 + [900] * 6
    vols.append(2500 if burst else 900)
    return vols


class TestRoundedPattern(unittest.TestCase):
    def test_rounded_bottom_confirmed(self):
        hits = detect_rounded_patterns(make_df(rounded_bottom_closes(), arc_vols()))
        rb = [h for h in hits if h["type"] == "ROUNDED_BOTTOM"]
        assert rb and rb[0]["status"] == "CONFIRMED"
        assert rb[0]["target"] > rb[0]["neckline"] > rb[0]["p2"]

    def test_rounded_top_confirmed(self):
        closes = [200 - c for c in rounded_bottom_closes()]
        hits = detect_rounded_patterns(make_df(closes, arc_vols()))
        rt = [h for h in hits if h["type"] == "ROUNDED_TOP"]
        assert rt and rt[0]["status"] == "CONFIRMED"
        assert rt[0]["target"] < rt[0]["neckline"] < rt[0]["p2"]

    def test_no_volume_breakout_is_forming(self):
        hits = detect_rounded_patterns(
            make_df(rounded_bottom_closes(), arc_vols(burst=False)))
        rb = [h for h in hits if h["type"] == "ROUNDED_BOTTOM"]
        assert rb and rb[0]["status"] == "FORMING"

    def test_w_bottom_not_rounded(self):
        # W底中間峰反彈過大，不應誤報圓弧底
        closes = interp([(0, 130), (20, 115), (35, 100), (50, 112),
                         (65, 101), (82, 118)])
        vols = [2000] * 30 + [700] * 40 + [900] * 12 + [2500]
        hits = detect_rounded_patterns(make_df(closes, vols))
        assert not [h for h in hits if h["type"] == "ROUNDED_BOTTOM"]

    def test_v_shape_rejected(self):
        # 線性 V 形急跌急漲，曲率不足不報圓弧底
        closes = interp([(0, 130), (20, 115), (50, 100), (82, 118)])
        vols = [2000] * 25 + [700] * 50 + [900] * 7 + [2500]
        assert detect_rounded_patterns(make_df(closes, vols)) == []

    def test_platform_no_pattern(self):
        closes = [100 + (0.3 if i % 2 else -0.3) for i in range(90)]
        assert detect_rounded_patterns(make_df(closes)) == []

    def test_shallow_arc_rejected(self):
        # 弧深不足 6% 不報
        closes = [110 - 5 * i / 20 for i in range(20)]
        closes += [100 + 5 * ((i - 30) / 30) ** 2 for i in range(61)]
        closes.append(106)
        assert detect_rounded_patterns(make_df(closes, arc_vols())) == []

    def test_neckline_and_target_numeric(self):
        # 真左緣 115、弧底 100：頸線與等距目標不可系統性漂移
        hits = detect_rounded_patterns(make_df(rounded_bottom_closes(), arc_vols()))
        rb = [h for h in hits if h["type"] == "ROUNDED_BOTTOM"][0]
        assert abs(rb["neckline"] - 115) <= 2
        assert abs(rb["target"] - 130) <= 4

    def test_breakout_dwell_still_confirmed(self):
        # 突破後在頸線上方停留 5 根，仍應判確立而非蓄勢
        closes = rounded_bottom_closes()[:-1] + [119] * 5
        vols = arc_vols()[:-1] + [900] * 4 + [2500]
        hits = detect_rounded_patterns(make_df(closes, vols))
        rb = [h for h in hits if h["type"] == "ROUNDED_BOTTOM"]
        assert rb and rb[0]["status"] == "CONFIRMED"

    def test_incomplete_arc_no_fake_neckline(self):
        # 右側只回復到 109.6（真左緣 115），不應生出假頸線
        closes = [130 - 15 * i / 20 for i in range(20)]
        closes += [100 + 15 * ((i - 30) / 30) ** 2 for i in range(56)]
        closes += [109.6] * 3
        vols = [2000] * 25 + [700] * 45 + [900] * 9
        assert detect_rounded_patterns(make_df(closes, vols)) == []

    def test_no_prior_trend_rejected(self):
        # 左緣前走平或上漲，深弧不能自己冒充前段趨勢
        arc = [100 + 15 * ((i - 30) / 30) ** 2 for i in range(61)] + [118]
        for prior in ([115] * 20, [100 + 15 * i / 20 for i in range(20)]):
            hits = detect_rounded_patterns(make_df(prior + arc, arc_vols()))
            assert not [h for h in hits if h["type"] == "ROUNDED_BOTTOM"]

    def test_m_top_not_rounded(self):
        closes = interp([(0, 70), (20, 85), (35, 100), (50, 88),
                         (65, 99), (82, 82)])
        vols = [2000] * 30 + [700] * 40 + [900] * 12 + [2500]
        hits = detect_rounded_patterns(make_df(closes, vols))
        assert not [h for h in hits if h["type"] == "ROUNDED_TOP"]

    def test_shallow_prior_trend_rejected(self):
        # 前段只跌 120->115（4.3% < 8%），滑左緣進弧內也不能製造趨勢
        arc = [100 + 15 * ((i - 30) / 30) ** 2 for i in range(61)] + [118]
        closes = [120 - 5 * i / 20 for i in range(20)] + arc
        hits = detect_rounded_patterns(make_df(closes, arc_vols()))
        assert not [h for h in hits if h["type"] == "ROUNDED_BOTTOM"]

    def test_crash_rebound_prior_rejected(self):
        # 急跌後反彈進弧，不是下跌趨勢
        arc = [100 + 15 * ((i - 30) / 30) ** 2 for i in range(61)] + [118]
        closes = ([135 - 30 * i / 10 for i in range(10)]
                  + [105 + 10 * i / 10 for i in range(10)] + arc)
        hits = detect_rounded_patterns(make_df(closes, arc_vols()))
        assert not [h for h in hits if h["type"] == "ROUNDED_BOTTOM"]

    def test_neckline_stable_regardless_of_today_volume(self):
        # 同一弧跳空到 122：有無今日爆量，頸線都應一致
        closes = rounded_bottom_closes()[:-1] + [122]
        with_vol = detect_rounded_patterns(make_df(closes, arc_vols()))
        no_vol = detect_rounded_patterns(
            make_df(closes, arc_vols(burst=False)))
        rb_vol = [h for h in with_vol if h["type"] == "ROUNDED_BOTTOM"][0]
        rb_no = [h for h in no_vol if h["type"] == "ROUNDED_BOTTOM"][0]
        assert rb_vol["neckline"] == rb_no["neckline"]
        assert rb_vol["status"] == "CONFIRMED"
        assert rb_no["status"] == "FORMING"

    def test_dwell_after_breakout_stays_confirmed(self):
        # 突破日有量、隔天起量能正常，仍維持確立不翻回蓄勢
        closes = rounded_bottom_closes() + [119] * 12
        vols = arc_vols() + [900] * 12
        hits = detect_rounded_patterns(make_df(closes, vols))
        rb = [h for h in hits if h["type"] == "ROUNDED_BOTTOM"]
        assert rb and rb[0]["status"] == "CONFIRMED"

    def test_shallow_prior_near_threshold_rejected(self):
        # 前段 122->115（6.1% < 8%）門檻附近也不能滑左緣製造趨勢
        arc = [100 + 15 * ((i - 30) / 30) ** 2 for i in range(61)] + [118]
        closes = [122 - 7 * i / 20 for i in range(20)] + arc
        hits = detect_rounded_patterns(make_df(closes, arc_vols()))
        assert not [h for h in hits if h["type"] == "ROUNDED_BOTTOM"]

    def test_spike_prior_rejected(self):
        # 前段平盤、僅開頭尖峰 125 三日，不算下跌趨勢
        arc = [100 + 15 * ((i - 30) / 30) ** 2 for i in range(61)] + [118]
        closes = [125] * 3 + [116 - i / 17 for i in range(17)] + arc
        hits = detect_rounded_patterns(make_df(closes, arc_vols()))
        assert not [h for h in hits if h["type"] == "ROUNDED_BOTTOM"]

    def test_w_bottom_dwell_stays_confirmed(self):
        # W底帶量突破後量能回正常，型態不消失、維持確立
        closes = interp([(0, 120), (15, 100), (25, 110), (35, 101),
                         (45, 114)]) + [114, 114]
        vols = [2000] * 20 + [800] * 25 + [2000, 800, 800]
        hits = detect_double_patterns(make_df(closes, vols))
        w = [h for h in hits if h["type"] == "W_BOTTOM"]
        assert w and w[0]["status"] == "CONFIRMED"

    def test_shallow_prior_123_124_rejected(self):
        arc = [100 + 15 * ((i - 30) / 30) ** 2 for i in range(61)] + [118]
        for start in (123, 124):
            closes = [start - (start - 115) * i / 20 for i in range(20)] + arc
            hits = detect_rounded_patterns(make_df(closes, arc_vols()))
            assert not [h for h in hits if h["type"] == "ROUNDED_BOTTOM"]

    def test_steep_prior_trend_detected(self):
        # 前段更陡（135->115）不應反而偵測不到
        arc = [100 + 15 * ((i - 30) / 30) ** 2 for i in range(61)] + [118]
        closes = [135 - 20 * i / 20 for i in range(20)] + arc
        hits = detect_rounded_patterns(make_df(closes, arc_vols()))
        rb = [h for h in hits if h["type"] == "ROUNDED_BOTTOM"]
        assert rb and rb[0]["status"] == "CONFIRMED"
        assert abs(rb[0]["neckline"] - 115) <= 2

    def test_false_breakout_then_recross_no_volume(self):
        # 帶量假突破跌回、再無量站回，不算確立
        closes = rounded_bottom_closes() + [112, 112, 117]
        vols = arc_vols() + [900, 900, 900]
        hits = detect_rounded_patterns(make_df(closes, vols))
        rb = [h for h in hits if h["type"] == "ROUNDED_BOTTOM"]
        assert rb and rb[0]["status"] == "FORMING"

    def test_early_spike_prior_no_false_confirm(self):
        # 前段開頭單根尖峰 160 不應逼出滑移假左緣：
        # 現價 113.5 在真頸線 115 下方，最多只能蓄勢
        arc = [100 + 15 * ((i - 30) / 30) ** 2 for i in range(61)]
        prior = [160] + [128 - 12.32 * k / 18 for k in range(19)]
        hits = detect_rounded_patterns(make_df(prior + arc + [113.5], arc_vols()))
        rb = [h for h in hits if h["type"] == "ROUNDED_BOTTOM"]
        assert not rb or rb[0]["status"] == "FORMING"

    def test_long_prior_trend_neckline_stable(self):
        # 前段趨勢 40 根 + 突破後續漲，頸線不可膨脹成擴大版假弧
        prior = [165 - 1.25 * i for i in range(40)]
        arc = [100 + 15 * ((i - 30) / 30) ** 2 for i in range(1, 68)]
        closes = prior + arc
        vols = [2000] * 45 + [700] * 50 + [900] * (len(closes) - 96) + [2500]
        hits = detect_rounded_patterns(make_df(closes, vols))
        rb = [h for h in hits if h["type"] == "ROUNDED_BOTTOM"]
        assert rb and rb[0]["status"] == "CONFIRMED"
        assert abs(rb[0]["neckline"] - 115) <= 2
        assert abs(rb[0]["target"] - 130) <= 4

    def test_insufficient_data(self):
        assert detect_rounded_patterns(make_df([100] * 30)) == []
        assert detect_rounded_patterns(None) == []


if __name__ == "__main__":
    unittest.main()
