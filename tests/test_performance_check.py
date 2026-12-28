# -*- coding: utf-8 -*-
"""輕量績效體檢測試（validation.performance_check）：逐筆統計口徑。"""
import math
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from validation import performance_check, walk_forward_validation

BREAKOUT = "🚨【強勢突破】"
TRAP = "💀【出貨陷阱】"


def samples(rets, signal=BREAKOUT):
    return [{"date": "2026-12-18", "signal": signal, "return_pct": r}
            for r in rets]


class TestPerformanceCheck(unittest.TestCase):
    def test_basic_metrics(self):
        s = performance_check(samples([10.0, -5.0, 0.0, 5.0]))["overall"]
        self.assertEqual(s["n"], 4)
        self.assertEqual(s["wins"], 2)          # 0 報酬不算勝
        self.assertAlmostEqual(s["win_rate"], 0.5)
        self.assertAlmostEqual(s["avg_return"], 2.5)
        self.assertAlmostEqual(s["expectancy"], 2.5)
        self.assertAlmostEqual(s["avg_win"], 7.5)
        self.assertAlmostEqual(s["avg_loss"], -5.0)
        self.assertAlmostEqual(s["payoff_ratio"], 1.5)
        self.assertAlmostEqual(s["profit_factor"], 3.0)
        self.assertEqual(s["best"], 10.0)
        self.assertEqual(s["worst"], -5.0)
        self.assertAlmostEqual(s["median"], 2.5)
        self.assertIsNotNone(s["stdev"])
        self.assertFalse(s["sufficient"])       # <30 標樣本不足
        self.assertEqual(s["verdict"], "樣本不足")

    def test_trap_separate_direction_adjusted(self):
        data = samples([10.0]) + samples([-4.0, 2.0], signal=TRAP)
        r = performance_check(data)
        self.assertEqual(r["overall"]["n"], 1)  # 陷阱不混入整體買訊
        self.assertIsNotNone(r["trap"])
        # 陷阱跌 4% 算判對 +4、漲 2% 算判錯 -2
        self.assertAlmostEqual(r["trap"]["avg_return"], 1.0)
        self.assertAlmostEqual(r["trap"]["win_rate"], 0.5)
        self.assertAlmostEqual(r["trap"]["best"], 4.0)
        self.assertAlmostEqual(r["trap"]["worst"], -2.0)

    def test_no_losses_infinite_ratios(self):
        s = performance_check(samples([3.0, 1.0]))["overall"]
        self.assertEqual(s["payoff_ratio"], math.inf)
        self.assertEqual(s["profit_factor"], math.inf)
        self.assertIsNone(s["avg_loss"])

    def test_no_wins_and_empty(self):
        s = performance_check(samples([-2.0, -1.0]))["overall"]
        self.assertIsNone(s["avg_win"])
        self.assertIsNone(s["payoff_ratio"])
        self.assertAlmostEqual(s["profit_factor"], 0.0)
        empty = performance_check([])
        self.assertEqual(empty["total_n"], 0)
        self.assertEqual(empty["overall"]["n"], 0)
        self.assertIsNone(empty["overall"]["win_rate"])
        self.assertIsNone(empty["trap"])

    def test_bad_values_excluded_and_sufficient(self):
        data = samples([1.0] * 30) + samples([None, float("nan")])
        s = performance_check(data)["overall"]
        self.assertEqual(s["n"], 30)
        self.assertTrue(s["sufficient"])
        self.assertEqual(s["verdict"], "樣本足夠")


    def test_all_zero_single_and_boundary(self):
        z = performance_check(samples([0.0, 0.0]))["overall"]
        self.assertEqual(z["win_rate"], 0.0)
        self.assertIsNone(z["payoff_ratio"])
        self.assertIsNone(z["profit_factor"])
        one = performance_check(samples([3.0]))["overall"]
        self.assertIsNone(one["stdev"])
        s29 = performance_check(samples([1.0] * 29))["overall"]
        self.assertFalse(s29["sufficient"])
        # 標準差驗值：[10,-5,0,5] 樣本標準差
        import statistics
        s = performance_check(samples([10.0, -5.0, 0.0, 5.0]))["overall"]
        self.assertAlmostEqual(s["stdev"], statistics.stdev([10.0, -5.0, 0.0, 5.0]))


    def test_walk_forward_trap_avg_direction(self):
        r = walk_forward_validation(samples([-5.0] * 40, signal=TRAP))
        self.assertAlmostEqual(r["overall"]["avg_return"], 5.0)
        self.assertAlmostEqual(r["overall"]["win_rate"], 1.0)


if __name__ == "__main__":
    unittest.main()
