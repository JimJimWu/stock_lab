# -*- coding: utf-8 -*-
"""FinMind 三大法人買賣超（唯讀顯示用，不進評分/掃描/推播/紀錄）。

資料集 TaiwanStockInstitutionalInvestorsBuySell：每列 date/stock_id/
buy/name/sell，單位為股。分類：Foreign_Investor（外資，不含外資自營）、
Foreign_Dealer_Self（外資自營）、Investment_Trust（投信）、
Dealer_self（自營自行）、Dealer_Hedging（自營避險），舊制另有 Dealer
（自營合計）。平日約 20:00 更新，故 14:37 掃描當下最新多為前一交易日；
本模組僅供儀表板唯讀參考，不改變 V46 訊號定義與樣本。

Token 可選：未註冊約 300 次/小時、註冊 token 約 600 次/小時。
呼叫端由 Streamlit Secrets 或環境變數 FINMIND_TOKEN 讀取後傳入，
本模組不讀 secrets、不記錄 token。任何失敗都回傳 ok=False，不拋例外，
避免外部 API 故障拖垮儀表板。
"""
import datetime

import requests

FINMIND_API_URL = "https://api.finmindtrade.com/api/v4/data"
DATASET = "TaiwanStockInstitutionalInvestorsBuySell"

# 顯示分組：外資含外資自營、自營含自行+避險（+舊制 Dealer 合計）。
_GROUPS = {
    "foreign": ("Foreign_Investor", "Foreign_Dealer_Self"),
    "trust": ("Investment_Trust",),
    "dealer": ("Dealer", "Dealer_self", "Dealer_Hedging"),
}


def _net_lots(rows, names):
    """指定分類的買賣超合計，股換算成張（/1000）。"""
    total_shares = 0
    for row in rows:
        if row.get("name") in names:
            try:
                total_shares += int(row.get("buy") or 0) - int(row.get("sell") or 0)
            except (TypeError, ValueError):
                continue
    return total_shares / 1000.0


def summarize_institutional(rows):
    """把 FinMind 原始列整理成最新日 + 近 5 個交易日累計（單位：張）。

    無有效資料回傳 None。日期以資料本身為準，不假設今天已更新。
    """
    valid = [r for r in (rows or []) if isinstance(r, dict) and r.get("date")]
    if not valid:
        return None
    dates = sorted({str(r["date"]) for r in valid})
    latest = dates[-1]
    recent_dates = dates[-5:]
    latest_rows = [r for r in valid if str(r["date"]) == latest]
    recent_rows = [r for r in valid if str(r["date"]) in recent_dates]

    summary = {"date": latest, "days": len(recent_dates)}
    for key, names in _GROUPS.items():
        summary[key + "_lots"] = _net_lots(latest_rows, names)
        summary[key + "_5d_lots"] = _net_lots(recent_rows, names)
    summary["total_lots"] = sum(summary[k + "_lots"] for k in _GROUPS)
    summary["total_5d_lots"] = sum(summary[k + "_5d_lots"] for k in _GROUPS)
    return summary


def fetch_institutional(stock_id, *, token="", today=None, lookback_days=21,
                        timeout=10, getter=None):
    """抓近 lookback_days 天三大法人買賣超並整理；失敗回 ok=False。

    getter 可注入（測試用），介面同 requests.get(url, headers, params, timeout)。
    """
    stock_id = str(stock_id or "").strip().upper()
    # 去掉 Yahoo 後綴（2330.TW -> 2330），FinMind 用純代碼
    for suffix in (".TW", ".TWO"):
        if stock_id.endswith(suffix):
            stock_id = stock_id[: -len(suffix)]
            break
    if not stock_id:
        return {"ok": False, "error": "無股票代碼", "summary": None}

    end = today or datetime.date.today()
    start = end - datetime.timedelta(days=lookback_days)
    params = {
        "dataset": DATASET,
        "data_id": stock_id,
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
    }
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    get = getter or requests.get
    try:
        resp = get(FINMIND_API_URL, headers=headers, params=params, timeout=timeout)
    except Exception:
        return {"ok": False, "error": "FinMind 連線失敗", "summary": None}

    status = getattr(resp, "status_code", None)
    if status != 200:
        hint = "（可能已達 API 額度上限）" if status in (402, 429) else ""
        return {"ok": False, "error": f"FinMind 回應異常 HTTP {status}{hint}",
                "summary": None}
    try:
        payload = resp.json()
    except Exception:
        return {"ok": False, "error": "FinMind 回應無法解析", "summary": None}
    if not isinstance(payload, dict) or payload.get("status") not in (200, "200", None):
        return {"ok": False, "error": "FinMind 回應異常", "summary": None}

    summary = summarize_institutional(payload.get("data"))
    if summary is None:
        return {"ok": False, "error": "FinMind 尚無此股三大法人資料", "summary": None}
    return {"ok": True, "error": "", "summary": summary}
