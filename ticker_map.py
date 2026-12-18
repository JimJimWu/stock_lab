# -*- coding: utf-8 -*-
"""ticker 後綴對應（修 P1-16）。

依據 full_market_dict.json：該檔由 update_tickers.py 自證交所（上市
.TW）與櫃買中心（上櫃 .TWO）官方名單產生，key 已帶正確後綴。
以它建「純代號 -> 後綴」對照表，app / auto_scan / backtest 共用，
取代舊的硬寫三檔＋長度猜測。名單查不到時才退回舊猜測順序，
且呼叫端仍保留失敗換後綴重試。
"""
import json
import os

_BASE_DIR = os.path.dirname(os.path.abspath(__file__))
_MAP_CACHE = None


def _load_map():
    global _MAP_CACHE
    if _MAP_CACHE is not None:
        return _MAP_CACHE
    mapping = {}
    try:
        with open(os.path.join(_BASE_DIR, "full_market_dict.json"),
                  encoding="utf-8") as f:
            data = json.load(f)
        for key in data:
            code, dot, suffix = str(key).partition(".")
            if dot and suffix.upper() in ("TW", "TWO"):
                mapping[code.strip().upper()] = "." + suffix.upper()
    except Exception:
        mapping = {}
    _MAP_CACHE = mapping
    return mapping


def pure_code(sid):
    return str(sid).split("(")[0].split(" ")[0].split(".")[0].strip().upper()


def suffix_candidates(sid):
    """回傳依優先序的後綴清單。已帶後綴者只回該後綴。"""
    raw = str(sid).split("(")[0].split(" ")[0].strip()
    upper = raw.upper()
    if upper.endswith(".TWO"):
        return [".TWO"]
    if upper.endswith(".TW"):
        return [".TW"]
    code = pure_code(sid)
    known = _load_map().get(code)
    if known:
        other = ".TW" if known == ".TWO" else ".TWO"
        return [known, other]
    # 名單查不到（ETF/新上市等）：退回舊猜測，呼叫端失敗會換後綴重試。
    # 3595/7853 為舊硬寫清單中不在官方名單的兩檔，保留為最後提示。
    if code in ("3595", "7853"):
        return [".TWO", ".TW"]
    if len(code) == 6:
        return [".TWO", ".TW"]
    return [".TW", ".TWO"]


def ticker_candidates(sid):
    code = pure_code(sid)
    return [f"{code}{s}" for s in suffix_candidates(sid)]
