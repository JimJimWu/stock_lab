# -*- coding: utf-8 -*-
"""訊號紀錄 / 推播狀態 / Discord 發送的共用邏輯（修 P1-11、P1-13、P1-14、P1-15）。

app.py（網頁）與 auto_scan.py（背景掃描）共用同一份實作，避免兩邊漂移：
- signal_history.csv 用 csv 模組寫入（逗號正確跳脫）、同日同股同訊號去重、
  股票代號統一純代號（去 .TW/.TWO 後綴）。
- 狀態檔路徑一律以本模組所在目錄（BASE_DIR）為準，不依 cwd。
- tracker 只記錄「已成功推播」者，合併寫入不整包覆寫。
- radar_elite.json 含日期與分數、不含出貨陷阱、空結果也覆寫。
- Discord 發送檢查回傳值，429/5xx/例外有限次數退避重試；
  錯誤訊息絕不包含 webhook URL。
本模組不依賴 Streamlit，可獨立單元測試；HTTP 與 sleep 可注入假物件。
"""
import csv
import json
import os
import time

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SIGNAL_HISTORY_PATH = os.path.join(BASE_DIR, "signal_history.csv")
RADAR_ELITE_PATH = os.path.join(BASE_DIR, "radar_elite.json")
TRACKER_STATE_PATH = os.path.join(BASE_DIR, "tracker_state.json")

CSV_HEADER = ["日期時間", "股票代號", "股票名稱", "觸發價格", "核心訊號", "技術與量能"]


def normalize_sid(sid):
    """統一純代號：去 .TW/.TWO 等後綴與空白（P1-11）。"""
    return str(sid).strip().split(".")[0].strip()


def _pure_name(sname):
    sname = str(sname)
    if "(" in sname and ")" in sname:
        return sname.split("(", 1)[1].split(")", 1)[0]
    return sname


def _embed_texts(embed):
    desc = (
        str(embed.get("description", ""))
        .replace("*", "")
        .replace("`", "")
        .replace("\n", " | ")
    )
    tech_vol = ""
    for field in embed.get("fields", []) or []:
        if "技術" in str(field.get("name", "")):
            tech_vol = str(field.get("value", "")).replace("\n", " | ").replace("`", "")
    return desc, tech_vol


def signal_key_from_desc(desc):
    """從核心訊號文字抽出訊號本體（表面型態）作去重鍵。

    desc 含分數與連結，每次掃描都不同；同日同股同訊號應以訊號本體判定。
    無表面型態標記時退回整段文字。
    """
    text = str(desc)
    marker = "表面型態："
    if marker in text:
        key = text.split(marker, 1)[1].strip()
        # 葛蘭碧附加標註不影響去重鍵（同日同股同主訊號只記一次）
        return key.split("｜同時符合葛蘭碧", 1)[0].strip()
    return text.strip()


def _existing_keys(log_file, date_str):
    keys = set()
    if not os.path.isfile(log_file):
        return keys
    try:
        with open(log_file, encoding="utf-8-sig", newline="") as f:
            for row in csv.reader(f):
                if len(row) < 5 or row[0].strip() == CSV_HEADER[0]:
                    continue
                if row[0].strip()[:10] != date_str:
                    continue
                keys.add((normalize_sid(row[1]), signal_key_from_desc(row[4])))
    except OSError:
        pass
    return keys


def log_signal_to_csv(sid, sname, price, embed, log_file=None, now=None):
    """寫入訊號紀錄；同日同股同訊號已存在則不重複 append。

    回傳 True 表示有寫入新列，False 表示去重略過或寫入失敗。
    now 為 datetime（台灣時間），未給則用 tw_time.now_tw()。
    """
    log_file = log_file or SIGNAL_HISTORY_PATH
    if now is None:
        from tw_time import now_tw

        now = now_tw()
    now_time = now.strftime("%Y-%m-%d %H:%M:%S")
    date_str = now.strftime("%Y-%m-%d")
    pure_sid = normalize_sid(sid)
    desc, tech_vol = _embed_texts(embed)
    key = (pure_sid, signal_key_from_desc(desc))
    if key in _existing_keys(log_file, date_str):
        return False
    file_exists = os.path.isfile(log_file) and os.path.getsize(log_file) > 0
    try:
        with open(log_file, mode="a", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f)
            if not file_exists:
                writer.writerow(CSV_HEADER)
            writer.writerow(
                [now_time, pure_sid, _pure_name(sname), price, desc, tech_vol]
            )
        return True
    except OSError as e:
        print(f"寫入 CSV 失敗: {type(e).__name__}")
        return False


# --- tracker：只記已成功推播，合併寫入（P1-14） ---


def load_tracker(path=None):
    path = path or TRACKER_STATE_PATH
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            return data
    except (OSError, ValueError):
        pass
    return {}


def tracker_pushed_today(tracker, today_str):
    """今日已成功推播的 {純代號: 訊號}；tracker 日期非今日回空 dict。"""
    if tracker.get("date") != today_str:
        return {}
    return {
        normalize_sid(k): v
        for k, v in (tracker.get("signals") or {}).items()
    }


def tracker_previous_signals(tracker, today_str):
    """上一掃描日已推播的 {純代號: 訊號}，供連續通報比對。

    新格式存 prev_signals；舊格式只有 date/signals，日期非今日時即為上一日。
    """
    if tracker.get("date") == today_str:
        prev = tracker.get("prev_signals") or {}
    else:
        prev = tracker.get("signals") or {}
    return {normalize_sid(k): v for k, v in prev.items()}


def merge_tracker(tracker, today_str, pushed):
    """合併今日成功推播紀錄：保留今日先前已推播者，不因本輪沒出現就消失。

    pushed 為本輪成功推播的 {代號: 訊號}。無候選/無推播時 pushed 給空 dict，
    日期仍更新到今日（舊的 signals 轉存 prev_signals 供連續比對）。
    """
    pushed = {normalize_sid(k): v for k, v in (pushed or {}).items()}
    if tracker.get("date") == today_str:
        signals = tracker_pushed_today(tracker, today_str)
        signals.update(pushed)
        return {
            "date": today_str,
            "signals": signals,
            "prev_date": tracker.get("prev_date", ""),
            "prev_signals": tracker.get("prev_signals") or {},
        }
    return {
        "date": today_str,
        "signals": pushed,
        "prev_date": tracker.get("date", ""),
        "prev_signals": {
            normalize_sid(k): v
            for k, v in (tracker.get("signals") or {}).items()
        },
    }


def save_tracker(tracker, path=None):
    path = path or TRACKER_STATE_PATH
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(tracker, f, ensure_ascii=False)
    os.replace(tmp, path)


# --- radar_elite：含日期/分數、不含陷阱、空結果也覆寫（P1-14） ---


def build_elite(candidates, date_str):
    """由候選清單組 elite 名單；出貨陷阱不入列（警示不是精英買訊）。"""
    stocks = {}
    for c in candidates or []:
        if c.get("is_trap"):
            continue
        sid = normalize_sid(c.get("sid", ""))
        if not sid:
            continue
        stocks[sid] = {
            "name": _pure_name(c.get("sname", "")),
            "score": c.get("score"),
            "signal": c.get("status_msg", ""),
        }
    return {"date": date_str, "stocks": stocks}


def write_elite(candidates, date_str, path=None):
    """寫入 elite 名單；空結果也覆寫，不留過期名單。回傳寫入的 dict。"""
    path = path or RADAR_ELITE_PATH
    data = build_elite(candidates, date_str)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=4)
    os.replace(tmp, path)
    return data


def parse_elite(data, today_str, max_age_days=4):
    """解析 elite 檔案內容，回傳 (stocks, elite_date, is_stale)。

    stocks 為 {純代號: 名稱}。新格式含 date/stocks；舊格式為扁平
    {代號: 名稱}（無日期，視為日期未知但仍可用，相容部署過渡期）。
    有日期且距今超過 max_age_days 天視為過期，stocks 回空 dict。
    """
    if not isinstance(data, dict):
        return {}, "", True
    if "stocks" in data and isinstance(data.get("stocks"), dict):
        elite_date = str(data.get("date", ""))
        stocks = {}
        for sid, info in data["stocks"].items():
            name = info.get("name", "") if isinstance(info, dict) else str(info)
            stocks[normalize_sid(sid)] = name
        if elite_date:
            try:
                from datetime import date

                y, m, d = (int(x) for x in elite_date.split("-"))
                ty, tm, td = (int(x) for x in today_str.split("-"))
                age = (date(ty, tm, td) - date(y, m, d)).days
            except (ValueError, TypeError):
                return {}, elite_date, True
            if age > max_age_days or age < 0:
                return {}, elite_date, True
        return stocks, elite_date, False
    # 舊扁平格式
    stocks = {normalize_sid(k): str(v) for k, v in data.items()}
    return stocks, "", False


def load_elite(today_str, path=None, max_age_days=4):
    path = path or RADAR_ELITE_PATH
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}, "", True
    return parse_elite(data, today_str, max_age_days=max_age_days)


# --- Discord 發送：檢查回傳、有限重試（P1-15） ---


def _retry_after_seconds(response, attempt):
    wait = None
    headers = getattr(response, "headers", None) or {}
    raw = headers.get("Retry-After") or headers.get("retry-after")
    if raw is not None:
        try:
            wait = float(raw)
        except (TypeError, ValueError):
            wait = None
    if wait is None:
        try:
            body = response.json()
            if isinstance(body, dict) and body.get("retry_after") is not None:
                wait = float(body["retry_after"])
        except Exception:
            wait = None
    if wait is None:
        wait = min(2 ** attempt, 8)
    return max(0.0, min(wait, 30.0))


def send_discord(webhook_url, embed_data, post=None, sleep=None, max_attempts=3):
    """發送 Discord webhook，回傳 (成功 bool, 訊息 str)。

    429/5xx/網路例外退避重試，最多 max_attempts 次；其他非 2xx 直接失敗。
    訊息不含 webhook URL（例外文字可能夾帶 URL，只回例外型別）。
    post/sleep 可注入以便測試。
    """
    if not webhook_url:
        return False, "未填寫 Discord Webhook URL"
    if post is None:
        import requests

        post = requests.post
    if sleep is None:
        sleep = time.sleep
    payload = (
        {"content": embed_data}
        if isinstance(embed_data, str)
        else {"embeds": [embed_data]}
    )
    last_msg = "發送失敗"
    for attempt in range(max_attempts):
        try:
            response = post(webhook_url, json=payload, timeout=5)
        except Exception as e:
            last_msg = f"發送異常: {type(e).__name__}"
            if attempt + 1 < max_attempts:
                sleep(min(2 ** attempt, 8))
                continue
            return False, last_msg
        status = getattr(response, "status_code", None)
        if status in (200, 204):
            return True, "發送成功！"
        last_msg = f"發送失敗，狀態碼: {status}"
        if status == 429 or (isinstance(status, int) and status >= 500):
            if attempt + 1 < max_attempts:
                sleep(_retry_after_seconds(response, attempt))
                continue
        return False, last_msg
    return False, last_msg
