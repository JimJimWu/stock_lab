# -*- coding: utf-8 -*-
"""第五批狀態與推播可靠性測試（P1-11/13/14/15）。不真推播 Discord。"""
import csv
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import signal_log
from signal_log import (
    build_elite,
    log_signal_to_csv,
    merge_tracker,
    normalize_sid,
    parse_elite,
    send_discord,
    tracker_previous_signals,
    tracker_pushed_today,
    write_elite,
)

NOW = datetime(2026, 12, 18, 14, 30, 0)
STATUS = "💎【大戶惜售】量縮鎖碼，籌碼穩定"


def embed(score=50.0, status=STATUS):
    return {
        "description": f"🔥 綜合火力評分：{score} 分\n**表面型態**：**`{status}`**",
        "fields": [{"name": "📊 技術與成交量能", "value": "RSI：40\n量比：0.8x"}],
    }


class FakeResponse:
    def __init__(self, status_code, headers=None, body=None):
        self.status_code = status_code
        self.headers = headers or {}
        self._body = body

    def json(self):
        if self._body is None:
            raise ValueError("no json")
        return self._body


class TestCsvLog(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.path = os.path.join(self.dir, "signal_history.csv")

    def rows(self):
        with open(self.path, encoding="utf-8-sig", newline="") as f:
            return list(csv.reader(f))

    def test_dedupe_same_day_same_stock_same_signal(self):
        self.assertTrue(log_signal_to_csv("2330.TW", "台積電", 100, embed(), self.path, NOW))
        self.assertFalse(log_signal_to_csv("2330", "台積電", 101, embed(score=88), self.path, NOW))
        self.assertEqual(len(self.rows()), 2)

    def test_different_signal_or_day_writes(self):
        log_signal_to_csv("2330.TW", "台積電", 100, embed(), self.path, NOW)
        self.assertTrue(log_signal_to_csv(
            "2330.TW", "台積電", 100,
            embed(status="🚨【強勢突破】量能爆發且籌碼健康！"), self.path, NOW))
        self.assertTrue(log_signal_to_csv(
            "2330.TW", "台積電", 100, embed(), self.path,
            datetime(2026, 12, 21, 14, 30)))
        self.assertEqual(len(self.rows()), 4)

    def test_comma_in_name_and_desc_not_break_columns(self):
        log_signal_to_csv("9999.TWO", "測試,股", 10, embed(status="訊號,含逗號"), self.path, NOW)
        rows = self.rows()
        self.assertEqual(len(rows[1]), 6)
        self.assertEqual(rows[1][2], "測試,股")
        self.assertIn("訊號,含逗號", rows[1][4])

    def test_sid_normalized_pure_code(self):
        log_signal_to_csv("8299.TWO", "群聯", 10, embed(), self.path, NOW)
        self.assertEqual(self.rows()[1][1], "8299")
        self.assertEqual(normalize_sid(" 2330.TW "), "2330")
        self.assertEqual(normalize_sid("00679B.TWO"), "00679B")


class TestTracker(unittest.TestCase):
    def test_only_pushed_recorded_and_merge_keeps_today(self):
        tracker = {"date": "2026-12-18", "signals": {"2330": "訊號A"},
                   "prev_date": "2026-12-17", "prev_signals": {"2317": "訊號B"}}
        merged = merge_tracker(tracker, "2026-12-18", {"2454.TW": "訊號C"})
        self.assertEqual(merged["signals"], {"2330": "訊號A", "2454": "訊號C"})
        self.assertEqual(merged["prev_signals"], {"2317": "訊號B"})

    def test_no_candidates_updates_date_and_keeps_prev(self):
        tracker = {"date": "2026-12-17", "signals": {"2330.TW": "訊號A"}}
        merged = merge_tracker(tracker, "2026-12-18", {})
        self.assertEqual(merged["date"], "2026-12-18")
        self.assertEqual(merged["signals"], {})
        self.assertEqual(merged["prev_signals"], {"2330": "訊號A"})
        self.assertEqual(tracker_previous_signals(merged, "2026-12-18"),
                         {"2330": "訊號A"})
        self.assertEqual(tracker_pushed_today(merged, "2026-12-18"), {})

    def test_failed_push_not_in_tracker(self):
        ok, _ = send_discord("https://example.invalid/hook", embed(),
                             post=lambda *a, **k: FakeResponse(404),
                             sleep=lambda s: None)
        self.assertFalse(ok)
        pushed = {}
        if ok:
            pushed["2330"] = "訊號A"
        merged = merge_tracker({}, "2026-12-18", pushed)
        self.assertEqual(merged["signals"], {})


class TestElite(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.path = os.path.join(self.dir, "radar_elite.json")

    def test_build_excludes_trap_has_date_score(self):
        data = build_elite([
            {"sid": "2330.TW", "sname": "台積電", "score": 80, "status_msg": "金星", "is_trap": False},
            {"sid": "8299.TWO", "sname": "群聯", "score": 10, "status_msg": "陷阱", "is_trap": True},
        ], "2026-12-18")
        self.assertEqual(data["date"], "2026-12-18")
        self.assertEqual(list(data["stocks"]), ["2330"])
        self.assertEqual(data["stocks"]["2330"]["score"], 80)

    def test_empty_result_overwrites_stale(self):
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump({"2330.TW": "台積電"}, f)
        write_elite([], "2026-12-18", self.path)
        with open(self.path, encoding="utf-8") as f:
            data = json.load(f)
        self.assertEqual(data, {"date": "2026-12-18", "stocks": {}})

    def test_parse_stale_and_legacy(self):
        stocks, date, stale = parse_elite(
            {"date": "2026-12-01", "stocks": {"2330": {"name": "台積電"}}},
            "2026-12-18")
        self.assertTrue(stale)
        self.assertEqual(stocks, {})
        stocks, date, stale = parse_elite({"2330.TW": "台積電"}, "2026-12-18")
        self.assertFalse(stale)
        self.assertEqual(stocks, {"2330": "台積電"})
        stocks, _, stale = parse_elite(
            {"date": "2026-12-18", "stocks": {"2330": {"name": "台積電", "score": 80}}},
            "2026-12-21")
        self.assertFalse(stale)
        self.assertEqual(stocks, {"2330": "台積電"})


class TestDiscord(unittest.TestCase):
    def test_success(self):
        ok, _ = send_discord("https://example.invalid/hook", embed(),
                             post=lambda *a, **k: FakeResponse(204),
                             sleep=lambda s: None)
        self.assertTrue(ok)

    def test_429_retry_after_then_success(self):
        calls = []
        sleeps = []

        def post(*a, **k):
            calls.append(1)
            if len(calls) == 1:
                return FakeResponse(429, headers={"Retry-After": "2"})
            return FakeResponse(204)

        ok, _ = send_discord("https://example.invalid/hook", embed(),
                             post=post, sleep=sleeps.append)
        self.assertTrue(ok)
        self.assertEqual(len(calls), 2)
        self.assertEqual(sleeps, [2.0])

    def test_429_exhausts_retries(self):
        calls = []

        def post(*a, **k):
            calls.append(1)
            return FakeResponse(429, body={"retry_after": 0.5})

        ok, msg = send_discord("https://example.invalid/hook", embed(),
                               post=post, sleep=lambda s: None)
        self.assertFalse(ok)
        self.assertEqual(len(calls), 3)
        self.assertIn("429", msg)

    def test_exception_retries_and_no_url_in_msg(self):
        def post(*a, **k):
            raise ConnectionError("failed https://example.invalid/hook?token=SECRET")

        ok, msg = send_discord("https://example.invalid/hook", embed(),
                               post=post, sleep=lambda s: None)
        self.assertFalse(ok)
        self.assertNotIn("example.invalid", msg)
        self.assertNotIn("SECRET", msg)

    def test_empty_webhook(self):
        ok, _ = send_discord("", embed(), post=lambda *a, **k: FakeResponse(204))
        self.assertFalse(ok)


class TestAbsolutePaths(unittest.TestCase):
    def test_paths_not_depend_on_cwd(self):
        for p in (signal_log.SIGNAL_HISTORY_PATH,
                  signal_log.RADAR_ELITE_PATH,
                  signal_log.TRACKER_STATE_PATH):
            self.assertTrue(os.path.isabs(p))
            self.assertEqual(os.path.dirname(p), signal_log.BASE_DIR)
        old = os.getcwd()
        try:
            os.chdir(tempfile.mkdtemp())
            self.assertTrue(os.path.isabs(signal_log.TRACKER_STATE_PATH))
        finally:
            os.chdir(old)


if __name__ == "__main__":
    unittest.main()
