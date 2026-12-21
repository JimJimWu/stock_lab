"""AI 報告省 token：輸入指紋與重用判定（純函式，可獨立測試）。

原則：只有按按鈕才呼叫 AI（app.py 既有行為）；同一檔、同一天、
關鍵輸入沒實質變化時直接重用已存報告，不再呼叫 Gemini。
指紋對價格/指標先粗化（價格取整、比率取 1 位小數），盤中微小跳動
不會讓快取失效；日期不同或關鍵值明顯改變才重新生成。
"""
import hashlib
import json


def _coarsen(value):
    if isinstance(value, bool) or value is None:
        return value
    if isinstance(value, (int, float)):
        # 大數（價格/均線）取整；小數（比率/乖離）取 1 位
        return round(float(value)) if abs(value) >= 20 else round(float(value), 1)
    return str(value).strip()


def report_fingerprint(stock, date_str, inputs):
    payload = {"stock": str(stock), "date": str(date_str),
               "inputs": {k: _coarsen(v) for k, v in sorted(inputs.items())}}
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def should_reuse(existing_entry, fingerprint):
    """已存報告存在且指紋相同 → 重用，不呼叫 AI。舊報告無指紋視為不可重用。"""
    if not existing_entry or not fingerprint:
        return False
    return existing_entry.get("fingerprint") == fingerprint and bool(
        str(existing_entry.get("content", "")).strip())


def encyclopedia_fresh(entry, today_str):
    """百科今天已更新過 → 不重跑（產業百科一天內不會實質改變）。"""
    return bool(entry) and str(entry.get("last_updated", ""))[:10] == str(today_str)[:10]
