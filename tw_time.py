# -*- coding: utf-8 -*-
"""
台灣時間與今日 K 棒補齊的共用邏輯（修 P0-3 時區、P0-4 假 K、P1-10 盤前掃描）。

設計原則：
1. 所有「現在幾點 / 今天幾號」一律以 Asia/Taipei 為準，不依賴伺服器本地時區
   （Streamlit Cloud 與 GitHub Actions 都是 UTC，差 8 小時）。
2. 補今日 K 棒前必須同時滿足：週一至週五、台灣時間已開盤（>= 09:00）、
   且有「今日真的有交易」的可驗證訊號（當日 intraday 資料存在）。
   任一不滿足就保守不補，避免假日 / 盤前 / 停牌時把昨收複製成假今日 K。
3. 本模組不依賴 Streamlit，可獨立單元測試；app.py 與 auto_scan.py 共用。
"""
import datetime
from zoneinfo import ZoneInfo

TW_TZ = ZoneInfo("Asia/Taipei")

MARKET_OPEN = datetime.time(9, 0)
MARKET_CLOSE = datetime.time(13, 35)  # 與原 app.py 判定一致（含收盤後緩衝）


def now_tw():
    """現在的台灣時間（aware datetime）。"""
    return datetime.datetime.now(TW_TZ)


def today_tw():
    """今天的台灣日期。"""
    return now_tw().date()


def _as_tw(now):
    """把傳入時間正規化為台灣時間；naive 視為台灣時間。"""
    if now is None:
        return now_tw()
    if now.tzinfo is None:
        return now.replace(tzinfo=TW_TZ)
    return now.astimezone(TW_TZ)


def is_weekday(now=None):
    return _as_tw(now).weekday() < 5


def is_trading_hours(now=None):
    """週一至週五 09:00–13:35（台灣時間）。"""
    t = _as_tw(now)
    return t.weekday() < 5 and MARKET_OPEN <= t.time() <= MARKET_CLOSE


def has_opened_today(now=None):
    """今天（台灣）是否已開盤：週一至週五且 >= 09:00。收盤後仍為 True。"""
    t = _as_tw(now)
    return t.weekday() < 5 and t.time() >= MARKET_OPEN


def cache_ttl_seconds(now=None):
    """K 線快取 TTL：盤中 300 秒，盤後 / 假日 3600 秒。"""
    return 300 if is_trading_hours(now) else 3600


def intraday_has_today(intraday_index, today=None):
    """
    判斷 intraday 資料（例如 yfinance 1 分 K 的 index）是否包含今天（台灣）的交易。

    intraday_index 可為 pandas DatetimeIndex 或 datetime 的 iterable。
    無資料或無法判斷時回傳 False（保守：視為今日無交易訊號）。
    """
    if intraday_index is None:
        return False
    today = today or today_tw()
    try:
        stamps = list(intraday_index)
    except TypeError:
        return False
    if not stamps:
        return False
    last = stamps[-1]
    # pandas Timestamp / datetime 都有 tz_convert 或 tzinfo
    try:
        if getattr(last, "tzinfo", None) is not None:
            last = last.astimezone(TW_TZ)
        return last.date() == today
    except Exception:
        return False


def decide_kline_action(last_k_date, now=None, traded_today=None):
    """
    決定今日 K 棒要怎麼處理。回傳 (action, reason)：
    - ("append", ...)：最後一根早於今天，且確認今日有交易，補一根今日 K。
    - ("update", ...)：最後一根就是今天，且已開盤，用即時價更新它。
    - ("skip", reason)：不動，避免假 K 或覆寫舊資料。

    traded_today：今日是否有交易的可驗證訊號（True/False/None=未知）。
    未知（None）時保守不補。
    """
    t = _as_tw(now)
    today = t.date()
    if last_k_date is None:
        return "skip", "無歷史 K 線"
    if last_k_date > today:
        return "skip", "最後一根 K 日期晚於今天（資料異常）"
    if not has_opened_today(t):
        return "skip", "週末或盤前，今日尚未開盤"
    if last_k_date == today:
        return "update", "最後一根即今日 K，更新即時價"
    # last_k_date < today：需要確認今日真的有交易（排除假日 / 停牌）
    if traded_today is True:
        return "append", "今日有交易訊號，補今日 K"
    return "skip", "今日無交易訊號（假日 / 停牌 / 資料未到），不補假 K"


def apply_ohlcv_row(df, timestamp, values):
    """
    以欄名把 OHLCV 值寫入 df 的 timestamp 列（新列或既有列）。

    values: dict，例如 {"Open":..,"High":..,"Low":..,"Close":..,"Volume":..}
    其他欄位（Dividends / Stock Splits 等）新列時填 0.0，不用位置賦值。
    回傳同一個 df（就地修改）。
    """
    is_new = timestamp not in df.index
    for col, val in values.items():
        if col in df.columns:
            df.loc[timestamp, col] = val
    if is_new:
        for col in df.columns:
            if col not in values:
                try:
                    if df[col].isna().loc[timestamp]:
                        df.loc[timestamp, col] = 0.0
                except Exception:
                    pass
    return df


def overwrite_last_row_if_today(df, values, now=None):
    """
    auto_scan 用：只有最後一列就是今天（台灣）且已開盤時，才用即時價覆寫。
    回傳 (是否已覆寫, reason)。日期不符（假日 / 盤前 / 資料未到）不覆寫，
    避免把昨天的 K 棒改成今天的價格。
    """
    if df is None or len(df) == 0:
        return False, "無資料"
    last_ts = df.index[-1]
    try:
        last_date = last_ts.date()
    except Exception:
        return False, "最後一列日期無法判斷"
    action, reason = decide_kline_action(last_date, now=now, traded_today=None)
    if action != "update":
        return False, reason
    clean = {k: v for k, v in values.items() if v is not None}
    if not clean:
        return False, "無可用即時價"
    apply_ohlcv_row(df, last_ts, clean)
    return True, reason
