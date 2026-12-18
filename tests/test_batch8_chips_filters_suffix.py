# -*- coding: utf-8 -*-
"""第八批：量能流向正規化、前置濾網 fail-closed、ticker 後綴對應。"""
import os
import sys
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.modules.setdefault("yfinance", types.ModuleType("yfinance"))
sys.modules.setdefault("requests", types.ModuleType("requests"))

import pandas as pd  # noqa: E402

from signals import flow_score, volume_flow  # noqa: E402
from ticker_map import suffix_candidates, ticker_candidates  # noqa: E402


def _df(closes, vols):
    return pd.DataFrame({"Close": closes, "Volume": vols})


class TestVolumeFlow(unittest.TestCase):
    def test_fair_across_stock_sizes(self):
        closes = [10, 11, 12, 11, 12, 13]
        big = volume_flow(_df(closes, [50000] * 6))
        small = volume_flow(_df(closes, [50] * 6))
        self.assertEqual(big["ratio"], small["ratio"])
        self.assertEqual(big["ratio"], 0.6)
        self.assertEqual(flow_score(big["ratio"]), 100)

    def test_outflow_relative_threshold(self):
        down = volume_flow(_df([13, 12, 11, 12, 11, 10], [100] * 6))
        self.assertEqual(down["ratio"], -0.6)
        self.assertTrue(down["is_outflow"])
        mild = volume_flow(_df([10, 11, 10, 11, 10, 11], [100] * 6))
        self.assertFalse(mild["is_outflow"])
        self.assertFalse(mild["is_inflow"])

    def test_insufficient_data_neutral(self):
        f = volume_flow(_df([10, 11], [100, 100]))
        self.assertEqual(f["ratio"], 0)
        self.assertFalse(f["is_outflow"])


class TestSuffix(unittest.TestCase):
    def test_official_dict(self):
        self.assertEqual(ticker_candidates("2330")[0], "2330.TW")
        self.assertEqual(ticker_candidates("3081")[0], "3081.TWO")
        self.assertEqual(ticker_candidates("2330.TW"), ["2330.TW"])
        self.assertEqual(suffix_candidates("9999"), [".TW", ".TWO"])
        self.assertEqual(suffix_candidates("3595")[0], ".TWO")


class TestFailClosed(unittest.TestCase):
    def test_market_regime_unknown_blocks_breakout(self):
        import auto_scan
        with mock.patch.object(auto_scan.yf, "download",
                               return_value=pd.DataFrame(), create=True):
            regime = auto_scan.get_market_regime()
        self.assertEqual(regime["mode"], "UNKNOWN")
        self.assertFalse(regime["allow_breakout"])

    def test_eps_nan_blocked_by_filter(self):
        import auto_scan
        df = pd.DataFrame({
            "Close": [10.0] * 30, "Volume": [1000.0] * 30,
            "MA5": [10.0] * 30, "MA20": [10.0] * 30, "MA60": [10.0] * 30,
            "MA240": [10.0] * 30, "MACD_Hist": [0.0] * 30,
            "RSI": [30.0] * 30, "Vol_MA5": [1000.0] * 30,
        })
        regime = {"mode": "BULL", "allow_breakout": True,
                  "allow_bottom_fish": True}
        a_data = {"法人持股": 10.0, "EPS": float("nan"), "營收成長率": 5.0}
        with mock.patch.object(auto_scan, "get_stock_df", return_value=df), \
                mock.patch.object(auto_scan, "get_analysis_data",
                                  return_value=a_data):
            result = auto_scan.scan_and_notify(
                "2330", "台積電", "", is_full_market=True,
                market_regime=regime)
        self.assertFalse(result)


if __name__ == "__main__":
    unittest.main()
