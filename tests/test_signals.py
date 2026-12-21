# -*- coding: utf-8 -*-
"""signals.py 單元測試（P0-6、P1-3、P1-4、P1-6 陷阱獨立推播）。"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pandas as pd

from signals import (
    decide_signal,
    detect_divergence,
    detect_dragon_support,
    select_top_buy_candidates,
    select_vip_push_candidates,
    split_candidates,
)

STAR = "⭐【多指標共振】今日 KD+MACD 同步轉強買點！"


def base(**over):
    kw = dict(
        vol_ratio=1.0,
        chip_dumping=False,
        allow_breakout=True,
        current_price=100.0,
        prev_close=99.0,
        ma20=95.0,
        ma5=98.0,
        rsi=55.0,
        inst_val=10.0,
        has_star=False,
        star_msg="",
        dragon_support=None,
        divergence=False,
    )
    kw.update(over)
    return kw


class TestTrapIndependent(unittest.TestCase):
    def test_trap_with_star_stays_trap(self):
        # P0-6：爆量倒貨 + 金星 -> 陷阱警示，金星只作註記
        d = decide_signal(**base(vol_ratio=1.5, chip_dumping=True,
                                 has_star=True, star_msg=STAR))
        self.assertTrue(d["triggered"])
        self.assertTrue(d["is_trap"])
        self.assertEqual(d["primary"]["key"], "trap")
        self.assertIn("出貨陷阱", d["status_msg"])
        self.assertIn("仍以出貨警示為準", d["status_msg"])
        self.assertNotIn("強勢突破", d["status_msg"])
        self.assertEqual([s["key"] for s in d["secondary"]], ["star"])

    def test_trap_without_star(self):
        d = decide_signal(**base(vol_ratio=1.5, chip_dumping=True))
        self.assertTrue(d["is_trap"])
        self.assertEqual(d["primary"]["key"], "trap")
        self.assertEqual(d["secondary"], [])

    def test_trap_not_overwritten_by_dragon(self):
        d = decide_signal(**base(vol_ratio=1.5, chip_dumping=True,
                                 dragon_support="季線(60MA)"))
        self.assertEqual(d["primary"]["key"], "trap")
        self.assertEqual([s["key"] for s in d["secondary"]], ["dragon"])


class TestBreakoutPriceCondition(unittest.TestCase):
    def test_volume_down_day_not_breakout(self):
        # P1-3：爆量下跌（收盤 < 昨收）不算突破
        d = decide_signal(**base(vol_ratio=2.0, current_price=90.0,
                                 prev_close=99.0, ma20=95.0))
        self.assertNotIn("強勢突破", d["status_msg"])
        self.assertFalse(d["triggered"])

    def test_below_ma20_not_breakout(self):
        d = decide_signal(**base(vol_ratio=2.0, current_price=96.0,
                                 prev_close=94.0, ma20=98.0))
        self.assertFalse(d["triggered"])

    def test_volume_up_above_ma20_breakout(self):
        d = decide_signal(**base(vol_ratio=2.0, current_price=105.0,
                                 prev_close=99.0, ma20=95.0))
        self.assertEqual(d["primary"]["key"], "breakout")

    def test_market_blocks_breakout(self):
        d = decide_signal(**base(vol_ratio=2.0, current_price=105.0,
                                 allow_breakout=False))
        self.assertFalse(d["triggered"])


class TestPriorityAndSecondary(unittest.TestCase):
    def test_star_primary_breakout_secondary(self):
        d = decide_signal(**base(vol_ratio=2.0, current_price=105.0,
                                 has_star=True, star_msg=STAR))
        self.assertEqual(d["primary"]["key"], "star")
        self.assertEqual([s["key"] for s in d["secondary"]], ["breakout"])
        self.assertIn("同時符合", d["status_msg"])
        self.assertIn("強勢突破", d["status_msg"])

    def test_dragon_over_breakout_keeps_secondary(self):
        d = decide_signal(**base(vol_ratio=2.0, current_price=105.0,
                                 dragon_support="年線(240MA)"))
        self.assertEqual(d["primary"]["key"], "dragon")
        self.assertEqual([s["key"] for s in d["secondary"]], ["breakout"])

    def test_divergence_no_longer_suppressed(self):
        # 舊邏輯背離只在無訊號時補位；新邏輯收集後列次要
        d = decide_signal(**base(vol_ratio=0.5, rsi=35.0,
                                 current_price=100.0, ma5=98.0,
                                 inst_val=20.0, divergence=True))
        keys = [d["primary"]["key"]] + [s["key"] for s in d["secondary"]]
        self.assertIn("divergence", keys)

    def test_no_signal_neutral(self):
        d = decide_signal(**base())
        self.assertFalse(d["triggered"])
        self.assertIn("區間溫和", d["status_msg"])


class TestTrapNotInTop3(unittest.TestCase):
    def _cands(self):
        cands = [{"sid": f"B{i}", "score": 90 - i, "is_trap": False,
                  "status_msg": "🚨【強勢突破】"} for i in range(6)]
        cands.append({"sid": "TRAP", "score": 99, "is_trap": True,
                      "status_msg": "💀【出貨陷阱】"})
        return cands

    def test_trap_excluded_from_top3(self):
        top = select_top_buy_candidates(self._cands())
        self.assertEqual(len(top), 3)
        self.assertNotIn("TRAP", [c["sid"] for c in top])

    def test_split_separates_traps(self):
        buys, traps = split_candidates(self._cands())
        self.assertEqual([c["sid"] for c in traps], ["TRAP"])
        self.assertEqual(len(buys), 6)

    def test_min_score_applies_to_buys_only(self):
        cands = [{"sid": "A", "score": 10, "is_trap": False,
                  "status_msg": "🚨【強勢突破】"}]
        self.assertEqual(select_top_buy_candidates(cands), [])


class TestVipTop3(unittest.TestCase):
    def test_only_top3_vip_by_score(self):
        cands=[{"sid":f"V{i}","score":i*10,"is_vip":True,"has_star":True,"is_trap":False,"status_msg":"金星"} for i in range(1,7)]
        cands.append({"sid":"TRAP","score":999,"is_vip":True,"has_star":True,"is_trap":True,"status_msg":"出貨陷阱"})
        cands.append({"sid":"NONVIP","score":998,"is_vip":False,"has_star":True,"is_trap":False,"status_msg":"金星"})
        got=select_vip_push_candidates(cands)
        self.assertEqual([c["sid"] for c in got],["V6","V5","V4"])


class TestDragonDivergenceHelpers(unittest.TestCase):
    def _df(self, closes, rsis, volumes=None, ma60=100.0, ma240=200.0):
        n = len(closes)
        return pd.DataFrame({
            "Close": closes,
            "RSI": rsis,
            "Volume": volumes or [1000.0] * n,
            "MA60": [ma60] * n,
            "MA240": [ma240] * n,
        })

    def test_dragon_near_ma60(self):
        df = self._df([100.0] * 25, [30.0] * 25,
                      volumes=[1000.0] * 24 + [100.0])
        got = detect_dragon_support(df, 100.0, 100.0, 30.0, False, 5.0)
        self.assertEqual(got, "季線(60MA)")

    def test_dragon_blocked_by_dumping(self):
        df = self._df([100.0] * 25, [30.0] * 25,
                      volumes=[1000.0] * 24 + [100.0])
        self.assertIsNone(
            detect_dragon_support(df, 100.0, 100.0, 30.0, True, 5.0))

    def test_divergence_detected(self):
        closes = [110, 108, 106, 104, 102, 100, 98, 96, 94, 93]
        rsis = [30, 28, 26, 24, 22, 20, 21, 23, 25, 27]
        df = self._df(closes, rsis)
        self.assertTrue(detect_divergence(df, 93.0, 27.0, False))

    def test_divergence_blocked_by_dumping(self):
        closes = [110, 108, 106, 104, 102, 100, 98, 96, 94, 93]
        rsis = [30, 28, 26, 24, 22, 20, 21, 23, 25, 27]
        df = self._df(closes, rsis)
        self.assertFalse(detect_divergence(df, 93.0, 27.0, True))


if __name__ == "__main__":
    unittest.main()
