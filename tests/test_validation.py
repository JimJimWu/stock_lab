# -*- coding: utf-8 -*-
"""Walk-forward 驗證測試（validation.py）：folds 切分、CI、p 值、樣本不足。"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from validation import (
    MIN_SAMPLES,
    binomial_pvalue_greater,
    bootstrap_win_rate_ci,
    is_win,
    walk_forward_validation,
)

BREAKOUT = "🚨【強勢突破】"
TRAP = "💀【出貨陷阱】"


def make_samples(n, win_ratio=0.6, signal=BREAKOUT):
    """合成樣本：日期遞增，前 win_ratio 比例為正報酬。"""
    samples = []
    wins = round(n * win_ratio)
    for i in range(n):
        samples.append({
            "date": "2026-%02d-%02d" % (i // 28 + 1, i % 28 + 1),
            "signal": signal,
            "return_pct": 2.0 if i < wins else -1.0,
        })
    return samples


class TestWinDefinition(unittest.TestCase):
    def test_normal_and_trap(self):
        self.assertTrue(is_win(BREAKOUT, 1.0))
        self.assertFalse(is_win(BREAKOUT, -1.0))
        self.assertFalse(is_win(BREAKOUT, 0.0))
        self.assertTrue(is_win(TRAP, -1.0))
        self.assertFalse(is_win(TRAP, 1.0))


class TestBinomialPValue(unittest.TestCase):
    def test_known_values(self):
        self.assertAlmostEqual(binomial_pvalue_greater(10, 10), 0.5 ** 10)
        self.assertGreater(binomial_pvalue_greater(5, 10), 0.5)
        self.assertAlmostEqual(binomial_pvalue_greater(0, 10), 1.0)
        self.assertIsNone(binomial_pvalue_greater(0, 0))

    def test_more_wins_smaller_p(self):
        self.assertLess(binomial_pvalue_greater(80, 100),
                        binomial_pvalue_greater(60, 100))
        self.assertLess(binomial_pvalue_greater(80, 100), 0.05)


class TestBootstrapCI(unittest.TestCase):
    def test_ci_contains_rate_and_deterministic(self):
        flags = [True] * 60 + [False] * 40
        lo, hi = bootstrap_win_rate_ci(flags)
        self.assertLess(lo, 0.6)
        self.assertGreater(hi, 0.6)
        self.assertEqual((lo, hi), bootstrap_win_rate_ci(flags))

    def test_empty_and_all_win(self):
        self.assertEqual(bootstrap_win_rate_ci([]), (None, None))
        lo, hi = bootstrap_win_rate_ci([True] * 20)
        self.assertEqual((lo, hi), (1.0, 1.0))


class TestWalkForward(unittest.TestCase):
    def test_folds_split_and_expanding(self):
        result = walk_forward_validation(make_samples(100, win_ratio=0.6))
        overall = result["overall"]
        self.assertEqual(result["total_n"], 100)
        self.assertTrue(overall["sufficient"])
        self.assertEqual(len(overall["folds"]), 4)
        self.assertEqual(sum(f["n"] for f in overall["folds"]), 100)
        cums = [f["cumulative_n"] for f in overall["folds"]]
        self.assertEqual(cums, sorted(cums))
        self.assertEqual(cums[-1], 100)
        for a, b in zip(overall["folds"], overall["folds"][1:]):
            self.assertLessEqual(a["end_date"], b["start_date"])
        self.assertIsNotNone(overall["stability_std"])
        self.assertAlmostEqual(overall["win_rate"], 0.6)

    def test_significant_verdict(self):
        result = walk_forward_validation(make_samples(100, win_ratio=0.8))
        self.assertEqual(result["overall"]["verdict"], "顯著高於 50%")
        self.assertLess(result["overall"]["p_value"], 0.05)
        self.assertGreater(result["overall"]["ci_low"], 0.5)

    def test_insufficient_samples_not_hard_computed(self):
        result = walk_forward_validation(make_samples(MIN_SAMPLES - 1))
        overall = result["overall"]
        self.assertFalse(overall["sufficient"])
        self.assertEqual(overall["folds"], [])
        self.assertIsNone(overall["stability_std"])
        self.assertEqual(overall["verdict"], "樣本不足")

    def test_empty_samples(self):
        result = walk_forward_validation([])
        self.assertEqual(result["total_n"], 0)
        self.assertEqual(result["by_signal"], {})
        self.assertIsNone(result["overall"]["win_rate"])
        self.assertEqual(result["overall"]["verdict"], "樣本不足")

    def test_by_signal_and_trap_inversion(self):
        samples = (make_samples(40, win_ratio=0.75)
                   + make_samples(40, win_ratio=0.75, signal=TRAP))
        result = walk_forward_validation(samples)
        self.assertAlmostEqual(result["by_signal"][TRAP]["win_rate"], 0.25)
        self.assertAlmostEqual(result["by_signal"][BREAKOUT]["win_rate"], 0.75)

    def test_bad_rows_filtered_and_sorted(self):
        samples = make_samples(40)
        samples += [
            {"date": "2026-01-01", "signal": BREAKOUT, "return_pct": None},
            {"date": "2026-01-02", "signal": BREAKOUT,
             "return_pct": float("nan")},
            ("2025-12-31", BREAKOUT, 3.0),
        ]
        result = walk_forward_validation(list(reversed(samples)))
        self.assertEqual(result["total_n"], 41)
        self.assertEqual(result["overall"]["folds"][0]["start_date"],
                         "2025-12-31")


if __name__ == "__main__":
    unittest.main()
