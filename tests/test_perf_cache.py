# -*- coding: utf-8 -*-
"""P1-17 效能快取與 P2-1 版本一致性測試（全 mock，不連外）。"""
import pathlib
import unittest

from perf_cache import (
    TTLCache,
    get_session_cached,
    invalidate_session_cached,
)
from version import APP_VERSION

ROOT = pathlib.Path(__file__).resolve().parent.parent


class FakeClock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


class TestTTLCache(unittest.TestCase):
    def test_success_long_cached(self):
        clock = FakeClock()
        cache = TTLCache(clock=clock)
        calls = []

        def fetch():
            calls.append(1)
            return {"ok": True}

        for _ in range(3):
            self.assertEqual(
                cache.get_or_fetch("2330", fetch, success_ttl=3600),
                {"ok": True},
            )
        clock.advance(3599)
        cache.get_or_fetch("2330", fetch, success_ttl=3600)
        self.assertEqual(len(calls), 1)
        clock.advance(2)
        cache.get_or_fetch("2330", fetch, success_ttl=3600)
        self.assertEqual(len(calls), 2)

    def test_failure_only_short_cached(self):
        clock = FakeClock()
        cache = TTLCache(clock=clock)
        results = iter([None, None, {"ok": True}])
        calls = []

        def fetch():
            calls.append(1)
            return next(results)

        kw = dict(success_ttl=3600, failure_ttl=60)
        self.assertIsNone(cache.get_or_fetch("x", fetch, **kw))
        clock.advance(59)
        self.assertIsNone(cache.get_or_fetch("x", fetch, **kw))
        self.assertEqual(len(calls), 1)
        clock.advance(2)  # 失敗快取到期，自動重試而非凍結 1 小時
        self.assertIsNone(cache.get_or_fetch("x", fetch, **kw))
        self.assertEqual(len(calls), 2)
        clock.advance(61)
        self.assertEqual(cache.get_or_fetch("x", fetch, **kw), {"ok": True})
        clock.advance(600)  # 成功後長快取
        cache.get_or_fetch("x", fetch, **kw)
        self.assertEqual(len(calls), 3)

    def test_custom_is_success_and_invalidate(self):
        clock = FakeClock()
        cache = TTLCache(clock=clock)
        calls = []

        def fetch():
            calls.append(1)
            return ("UNKNOWN", 0, 0)

        kw = dict(success_ttl=3600, failure_ttl=60,
                  is_success=lambda v: v[0] != "UNKNOWN")
        cache.get_or_fetch("TWII", fetch, **kw)
        clock.advance(61)
        cache.get_or_fetch("TWII", fetch, **kw)
        self.assertEqual(len(calls), 2)
        cache.invalidate("TWII")
        cache.get_or_fetch("TWII", fetch, **kw)
        self.assertEqual(len(calls), 3)
        cache.invalidate()
        cache.get_or_fetch("TWII", fetch, **kw)
        self.assertEqual(len(calls), 4)

    def test_shared_info_fetched_once(self):
        # 模擬 analysis/margin/realtime 三路徑共用 get_ticker_info 快取
        clock = FakeClock()
        cache = TTLCache(clock=clock)
        calls = []

        def fetch_info():
            calls.append(1)
            return ("2330.TW", {"bid": 100, "grossMargins": 0.5})

        for _path in ("analysis", "margin", "realtime"):
            symbol, info = cache.get_or_fetch(
                "2330", fetch_info, success_ttl=60, failure_ttl=30,
                is_success=lambda r: bool(r[1]),
            )
            self.assertEqual(symbol, "2330.TW")
            self.assertTrue(info)
        self.assertEqual(len(calls), 1)


class TestSessionCache(unittest.TestCase):
    def test_cloud_read_cached_then_invalidated_on_write(self):
        clock = FakeClock()
        store = {}
        calls = []

        def loader():
            calls.append(1)
            return (object(), {"watchlist": {"2330": "台積電"}})

        kw = dict(success_ttl=300, failure_ttl=60,
                  is_success=lambda r: r[0] is not None, clock=clock)
        for _ in range(5):  # 同一 session 多處 load 不重複讀雲端
            get_session_cached(store, "cloud", loader, **kw)
        self.assertEqual(len(calls), 1)
        # 寫入/同步/刪除後主動失效，下次讀到最新
        invalidate_session_cached(store, "cloud")
        get_session_cached(store, "cloud", loader, **kw)
        self.assertEqual(len(calls), 2)
        # TTL 到期自動重讀（其他裝置變更最久 300 秒同步）
        clock.advance(301)
        get_session_cached(store, "cloud", loader, **kw)
        self.assertEqual(len(calls), 3)

    def test_cloud_failure_short_cached(self):
        clock = FakeClock()
        store = {}
        calls = []

        def loader():
            calls.append(1)
            return (None, {"watchlist": {}})

        kw = dict(success_ttl=300, failure_ttl=60,
                  is_success=lambda r: r[0] is not None, clock=clock)
        get_session_cached(store, "cloud", loader, **kw)
        clock.advance(61)
        get_session_cached(store, "cloud", loader, **kw)
        self.assertEqual(len(calls), 2)


class TestVersionConsistency(unittest.TestCase):
    def test_app_and_readme_use_single_version(self):
        app_src = (ROOT / "app.py").read_text(encoding="utf-8")
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("from version import APP_VERSION", app_src)
        self.assertIn('page_title=f"秉諺的黑馬雷達 {APP_VERSION}"', app_src)
        self.assertIn("__APP_VERSION__", app_src)
        self.assertIn(APP_VERSION, readme)
        for stale in ("V43.1", "v42.1", "V36.3", "V6.2"):
            self.assertNotIn(stale, readme)
        self.assertNotIn("黑馬雷達 V45", app_src)


if __name__ == "__main__":
    unittest.main()
