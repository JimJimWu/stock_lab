# -*- coding: utf-8 -*-
"""FinMind 三大法人唯讀顯示：整理邏輯與失敗不拋錯。

CI 只裝 pandas/numpy，finmind_data 會 import requests，先 stub。
"""
import datetime
import os
import sys
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.modules.setdefault("requests", types.ModuleType("requests"))

from finmind_data import (build_search_links, fetch_institutional,
                          fetch_month_revenue, summarize_institutional,
                          summarize_month_revenue)  # noqa: E402


def _row(date, name, buy, sell):
    return {"date": date, "stock_id": "2330", "name": name,
            "buy": buy, "sell": sell}


ROWS = [
    _row("2026-12-17", "Foreign_Investor", 2000000, 1000000),
    _row("2026-12-18", "Foreign_Investor", 31304729, 29057663),
    _row("2026-12-18", "Foreign_Dealer_Self", 0, 0),
    _row("2026-12-18", "Investment_Trust", 900000, 239000),
    _row("2026-12-18", "Dealer_self", 79000, 807000),
    _row("2026-12-18", "Dealer_Hedging", 189000, 493500),
]


class _Resp:
    def __init__(self, status_code=200, payload=None):
        self.status_code = status_code
        self._payload = payload

    def json(self):
        if isinstance(self._payload, Exception):
            raise self._payload
        return self._payload


class TestSummarize(unittest.TestCase):
    def test_latest_and_5d_lots(self):
        s = summarize_institutional(ROWS)
        self.assertEqual(s["date"], "2026-12-18")
        self.assertEqual(s["days"], 2)
        self.assertAlmostEqual(s["foreign_lots"], 2247.066)
        self.assertAlmostEqual(s["trust_lots"], 661.0)
        # 自營 = 自行 (-728) + 避險 (-304.5)
        self.assertAlmostEqual(s["dealer_lots"], -1032.5)
        self.assertAlmostEqual(s["foreign_5d_lots"], 3247.066)
        self.assertAlmostEqual(
            s["total_lots"],
            s["foreign_lots"] + s["trust_lots"] + s["dealer_lots"])

    def test_empty_and_bad_rows(self):
        self.assertIsNone(summarize_institutional([]))
        self.assertIsNone(summarize_institutional(None))
        self.assertIsNone(summarize_institutional([{"name": "x"}]))


class TestFetch(unittest.TestCase):
    def test_ok_and_params(self):
        seen = {}

        def getter(url, headers, params, timeout):
            seen.update(url=url, headers=headers, params=params)
            return _Resp(200, {"status": 200, "data": ROWS})

        r = fetch_institutional("2330.TW", token="t",
                                today=datetime.date(2026, 12, 21),
                                getter=getter)
        self.assertTrue(r["ok"])
        self.assertEqual(seen["params"]["dataset"],
                         "TaiwanStockInstitutionalInvestorsBuySell")
        self.assertEqual(seen["params"]["data_id"], "2330")
        self.assertEqual(seen["params"]["end_date"], "2026-12-21")
        self.assertEqual(seen["headers"], {"Authorization": "Bearer t"})

    def test_no_token_no_auth_header(self):
        seen = {}

        def getter(url, headers, params, timeout):
            seen["headers"] = headers
            return _Resp(200, {"status": 200, "data": ROWS})

        self.assertTrue(fetch_institutional("2330", getter=getter)["ok"])
        self.assertEqual(seen["headers"], {})

    def test_failures_graceful(self):
        def boom(url, headers, params, timeout):
            raise ConnectionError("down")

        self.assertFalse(fetch_institutional("2330", getter=boom)["ok"])
        quota = fetch_institutional(
            "2330", getter=lambda *a, **k: _Resp(402, {}))
        self.assertFalse(quota["ok"])
        self.assertIn("額度", quota["error"])
        bad_json = fetch_institutional(
            "2330", getter=lambda *a, **k: _Resp(200, ValueError("x")))
        self.assertFalse(bad_json["ok"])
        empty = fetch_institutional(
            "2330", getter=lambda *a, **k: _Resp(200, {"status": 200, "data": []}))
        self.assertFalse(empty["ok"])
        self.assertFalse(fetch_institutional("", getter=boom)["ok"])



REV = [
    {"revenue_year": 2025, "revenue_month": 11, "revenue": 1000, "create_time": "2025-12-10"},
    {"revenue_year": 2026, "revenue_month": 10, "revenue": 1200, "create_time": "2026-11-10"},
    {"revenue_year": 2026, "revenue_month": 11, "revenue": 1320, "create_time": "2026-12-10"},
    {"bad": 1},
]


class TestMonthRevenue(unittest.TestCase):
    def test_mom_yoy(self):
        s = summarize_month_revenue(REV)
        self.assertEqual((s["year"], s["month"]), (2026, 11))
        self.assertAlmostEqual(s["mom_pct"], 10.0)
        self.assertAlmostEqual(s["yoy_pct"], 32.0)
        self.assertIsNone(summarize_month_revenue([]))

    def test_fetch_and_links(self):
        seen = {}
        def getter(url, headers, params, timeout):
            seen.update(params=params)
            return _Resp(200, {"status": 200, "data": REV})
        r = fetch_month_revenue("2330.TW", today=datetime.date(2026, 12, 21), getter=getter)
        self.assertTrue(r["ok"])
        self.assertEqual(seen["params"]["dataset"], "TaiwanStockMonthRevenue")
        self.assertFalse(fetch_month_revenue("2330", getter=lambda *a, **k: _Resp(429, {}))["ok"])
        links = build_search_links("2330", "台積電")
        self.assertEqual(len(links), 4)
        self.assertTrue(all(u.startswith("https://") for _, u in links))
        self.assertIn("2330", links[2][1])


if __name__ == "__main__":
    unittest.main()
