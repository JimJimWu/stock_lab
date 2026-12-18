# -*- coding: utf-8 -*-
"""效能快取工具（修 P1-17）。

Streamlit 的 st.cache_data TTL 在裝飾時就定死，無法依「成功/失敗」
給不同 TTL：暫時性 Yahoo 故障（空 K 線、None、毛利/大盤抓不到）
會被長快取凍結最久 1 小時。這裡用手動時間戳快取取代：
成功才長快取，失敗只短快取（預設 60 秒）後自動重試。

本模組不依賴 Streamlit，可獨立單元測試（clock 可注入）。
"""
import threading
import time


class TTLCache:
    """程序內 TTL 快取：成功/失敗不同 TTL，thread-safe。"""

    def __init__(self, clock=time.monotonic):
        self._clock = clock
        self._store = {}
        self._lock = threading.Lock()

    def get_or_fetch(self, key, fetch, *, success_ttl, failure_ttl=60,
                     is_success=lambda v: v is not None):
        now = self._clock()
        with self._lock:
            entry = self._store.get(key)
            if entry is not None and entry[0] > now:
                return entry[1]
        value = fetch()
        ttl = success_ttl if is_success(value) else failure_ttl
        with self._lock:
            self._store[key] = (self._clock() + ttl, value)
        return value

    def invalidate(self, key=None):
        with self._lock:
            if key is None:
                self._store.clear()
            else:
                self._store.pop(key, None)


def get_session_cached(store, key, loader, *, success_ttl, failure_ttl=60,
                       is_success=lambda v: v is not None, clock=time.time):
    """session_state 內的 TTL 快取（store 為 dict-like）。

    雲端自選股/產業資料用：同一 session 內不重複 get_all_records，
    寫入/同步/刪除後由呼叫端 invalidate_session_cached 主動失效。
    讀取失敗（is_success 為 False）只短快取，避免故障被凍結。
    """
    now = clock()
    entry = store.get(key)
    if entry is not None and entry.get("expires_at", 0) > now:
        return entry["value"]
    value = loader()
    ttl = success_ttl if is_success(value) else failure_ttl
    store[key] = {"expires_at": clock() + ttl, "value": value}
    return value


def invalidate_session_cached(store, key):
    """主動失效 session 快取（寫入/同步/刪除後呼叫）。"""
    try:
        store.pop(key, None)
    except Exception:
        pass
