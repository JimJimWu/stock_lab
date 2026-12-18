# -*- coding: utf-8 -*-
"""第四批回測可信度測試（P0-5、P0-7、P1-7、P1-9、P1-12）。"""
import os
import sys
import tempfile
import unittest

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from backtest_core import (
    COST_PCT,
    atomic_write_csv,
    classify_sample_source,
    compute_forward_returns,
    count_bad_csv_lines,
    is_backfilled_star,
    summarize_win_rates,
)
from signals import check_bull_resonance_signal, golden_star_series


def make_prices(rows, start="2026-12-01"):
    idx = pd.bdate_range(start, periods=len(rows))
    return pd.DataFrame(rows, index=idx,
                        columns=["Open", "High", "Low", "Close"])


class TestForwardReturns(unittest.TestCase):
    def test_entry_is_next_day_open_not_trigger_close(self):
        # 觸發日收盤 100，次日跳空開 110、收 121：T+1 應以 110 進場
        prices = make_prices([
            (100, 101, 99, 100),
            (110, 122, 109, 121),
            (121, 122, 120, 121),
        ])
        res = compute_forward_returns(prices, prices.index[0].date())
        self.assertEqual(res["entry_price"], 110)
        self.assertAlmostEqual(res["T+1 報酬率(%)"],
                               round((121 / 110 - 1) * 100 - COST_PCT, 2))

    def test_cost_deducted(self):
        prices = make_prices([(100, 100, 100, 100), (100, 100, 100, 100)])
        res = compute_forward_returns(prices, prices.index[0].date())
        self.assertAlmostEqual(res["T+1 報酬率(%)"], round(-COST_PCT, 2))
        self.assertAlmostEqual(COST_PCT, 0.585)

    def test_peak_then_fall_not_padded(self):
        # T+3 曾漲 10%，T+10 跌回 -2%：舊版會墊到最高點，新版顯示真實值
        rows = [(100, 100, 100, 100), (100, 105, 100, 104),
                (104, 108, 103, 107), (107, 111, 106, 110)]
        rows += [(100, 101, 97, 98)] * 7
        prices = make_prices(rows)
        res = compute_forward_returns(prices, prices.index[0].date())
        self.assertAlmostEqual(res["T+10 報酬率(%)"],
                               round((98 / 100 - 1) * 100 - COST_PCT, 2))
        # 期間最高漲幅另列，不混入持有報酬
        self.assertGreater(res["T+10 期間最高漲幅(%)"], 9)

    def test_pending_when_no_future_data(self):
        prices = make_prices([(100, 100, 100, 100)])
        res = compute_forward_returns(prices, prices.index[0].date())
        self.assertTrue(res["pending"])
        self.assertTrue(np.isnan(res["T+1 報酬率(%)"]))

    def test_unmatured_period_is_nan(self):
        prices = make_prices([(100, 100, 100, 100)] * 4)
        res = compute_forward_returns(prices, prices.index[0].date())
        self.assertTrue(res["T+3_matured"])
        self.assertFalse(res["T+5_matured"])
        self.assertTrue(np.isnan(res["T+5 報酬率(%)"]))


class TestWinRates(unittest.TestCase):
    def test_zero_return_counts_in_denominator(self):
        df = pd.DataFrame({
            "訊號": ["🚨【強勢突破】"] * 4,
            "T+1 報酬率(%)": [5.0, 0.0, -1.0, np.nan],
        })
        out = summarize_win_rates(df, "訊號", reward_cols=["T+1 報酬率(%)"])
        row = out.iloc[0]
        self.assertEqual(row["樣本數"], 3)          # 0 計入、NaN 不計
        self.assertAlmostEqual(row["勝率(%)"], 33.3)  # 0 不算勝

    def test_trap_win_is_negative_return(self):
        df = pd.DataFrame({
            "訊號": ["💀【出貨陷阱】"] * 2,
            "T+1 報酬率(%)": [-3.0, 2.0],
        })
        out = summarize_win_rates(df, "訊號", reward_cols=["T+1 報酬率(%)"])
        self.assertAlmostEqual(out.iloc[0]["勝率(%)"], 50.0)


class TestSampleSource(unittest.TestCase):
    def test_backfilled_star_identification(self):
        sig = "🔥 綜合火力評分：85.0 分 | 表面型態：⭐【多指標共振】買點！"
        self.assertTrue(is_backfilled_star(sig, "2026-09-04 13:30:00"))
        self.assertFalse(is_backfilled_star(sig, "2026-11-18 16:05:27"))
        self.assertFalse(is_backfilled_star("🚨【強勢突破】85.0", "2026-09-04 13:30:00"))

    def test_backfilled_not_mixed_into_live(self):
        df = pd.DataFrame({
            "核心訊號": ["⭐【多指標共振】85.0 分", "⭐【多指標共振】90 分"],
            "日期時間": ["2026-09-04 13:30:00", "2026-11-18 16:05:27"],
            "T+1 報酬率(%)": [50.0, -1.0],
        })
        df["樣本來源"] = classify_sample_source(df)
        live = df[df["樣本來源"] == "即時"]
        self.assertEqual(len(live), 1)
        out = summarize_win_rates(
            live.assign(訊號="⭐【多指標共振】"), "訊號",
            reward_cols=["T+1 報酬率(%)"])
        self.assertAlmostEqual(out.iloc[0]["勝率(%)"], 0.0)


class TestGoldenStarNoLookahead(unittest.TestCase):
    def _df(self, n=30):
        idx = pd.bdate_range("2026-11-02", periods=n)
        base = np.linspace(100, 130, n)
        return pd.DataFrame({
            "Open": base, "High": base + 1, "Low": base - 1, "Close": base,
            "Volume": [1000.0] * n, "Vol_MA5": [1000.0] * n,
            "DIF": np.linspace(-1, 1, n), "DEA": np.zeros(n),
            "K": np.linspace(20, 80, n), "D": np.full(n, 50.0),
            "MACD_Hist": np.linspace(-1, 1, n),
        }, index=idx)

    def test_tomorrow_change_does_not_affect_today(self):
        df = self._df()
        before = golden_star_series(df).copy()
        df2 = df.copy()
        # 把最後一日指標改成極端值，倒數第二日判定不得改變
        df2.iloc[-1, df2.columns.get_loc("DIF")] = 999
        df2.iloc[-1, df2.columns.get_loc("K")] = 999
        after = golden_star_series(df2)
        pd.testing.assert_series_equal(before.iloc[:-1], after.iloc[:-1])

    def test_check_signal_uses_shared_definition(self):
        df = self._df()
        hit, msg = check_bull_resonance_signal(df)
        series = golden_star_series(df)
        expected = bool(series.iloc[-1]) or (
            bool(series.iloc[-2])
            and df["Close"].iloc[-1] >= df["Low"].iloc[-2])
        self.assertEqual(hit, expected)


class TestRawLogSafety(unittest.TestCase):
    def test_atomic_write_and_bad_lines(self):
        with tempfile.TemporaryDirectory() as tmp:
            raw = os.path.join(tmp, "signal_history.csv")
            with open(raw, "w", encoding="utf-8") as f:
                f.write("日期時間,股票代號,核心訊號\n")
                f.write("2026-12-01 14:30:00,2330,🚨【強勢突破】\n")
                f.write("壞列,只有兩欄\n")
            self.assertEqual(count_bad_csv_lines(raw), 1)
            raw_before = open(raw, encoding="utf-8").read()
            out = os.path.join(tmp, "signal_history_backtest.csv")
            atomic_write_csv(pd.DataFrame({"a": [1]}), out)
            self.assertTrue(os.path.exists(out))
            # 原始日誌未被覆寫
            self.assertEqual(open(raw, encoding="utf-8").read(), raw_before)
            self.assertEqual([f for f in os.listdir(tmp) if f.endswith(".tmp")], [])


if __name__ == "__main__":
    unittest.main()
