# -*- coding: utf-8 -*-
"""V46 紀元重置空資料防護：空日誌回測、空狀態檔、表頭-only CSV append。"""
import csv
import json
import os
import sys
import tempfile
import types
import unittest
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# CI 只裝 pandas/numpy；回測模組 import yfinance，空資料路徑用不到，先 stub
sys.modules.setdefault("yfinance", types.ModuleType("yfinance"))

import backtest_processor  # noqa: E402
from signal_log import (  # noqa: E402
    CSV_HEADER,
    load_elite,
    load_tracker,
    log_signal_to_csv,
    merge_tracker,
    tracker_pushed_today,
)


class TestEpochResetEmptyData(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def _path(self, name):
        return os.path.join(self.tmp.name, name)

    def test_backtest_header_only_writes_empty_report(self):
        log = self._path("signal_history.csv")
        out = self._path("signal_history_backtest.csv")
        with open(log, "w", encoding="utf-8-sig", newline="") as f:
            csv.writer(f).writerow(CSV_HEADER)
        backtest_processor.run_radar_backtest(log_file=log, output_file=out)
        with open(out, encoding="utf-8-sig", newline="") as f:
            rows = list(csv.reader(f))
        self.assertEqual(len(rows), 1)
        for col in ("樣本來源", "進場日期", "進場價格", "T+1 報酬率(%)"):
            self.assertIn(col, rows[0])

    def test_empty_tracker_and_elite(self):
        tracker_path = self._path("tracker_state.json")
        with open(tracker_path, "w", encoding="utf-8") as f:
            f.write("{}\n")
        tracker = load_tracker(tracker_path)
        self.assertEqual(tracker_pushed_today(tracker, "2026-12-18"), {})
        merged = merge_tracker(tracker, "2026-12-18", {"2330": "訊號"})
        self.assertEqual(merged["signals"], {"2330": "訊號"})
        self.assertEqual(merged["prev_signals"], {})
        elite_path = self._path("radar_elite.json")
        with open(elite_path, "w", encoding="utf-8") as f:
            json.dump({"date": "", "stocks": {}}, f)
        stocks, elite_date, stale = load_elite("2026-12-18", path=elite_path)
        self.assertEqual(stocks, {})
        self.assertEqual(elite_date, "")

    def test_log_signal_appends_to_header_only_csv(self):
        log = self._path("signal_history.csv")
        with open(log, "w", encoding="utf-8-sig", newline="") as f:
            csv.writer(f).writerow(CSV_HEADER)
        embed = {"description": "表面型態：🚨【強勢突破】", "fields": []}
        ok = log_signal_to_csv(
            "2330.TW", "台積電", 100.0, embed,
            log_file=log, now=datetime(2026, 12, 18, 14, 30),
        )
        self.assertTrue(ok)
        with open(log, encoding="utf-8-sig", newline="") as f:
            rows = list(csv.reader(f))
        self.assertEqual(rows[0], CSV_HEADER)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[1][1], "2330")


if __name__ == "__main__":
    unittest.main()
