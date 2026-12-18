# -*- coding: utf-8 -*-
"""回測計算核心（修 P0-5、P0-7、P1-7、P1-8、P1-12）。

不依賴 Streamlit / yfinance，可用合成資料單元測試。

口徑定義（與舊版不同，數字會變差但可信）：
- 進場：觸發日「次一交易日開盤價」進場（盤後掃描不可能用觸發日收盤成交）。
- T+N 報酬：第 N 個交易日收盤（T+1 = 進場日當日收盤）相對進場開盤價，
  再扣交易成本。進場與出場取自同一條 auto_adjust=True 還原序列。
- 交易成本：手續費買賣各 0.1425% + 證交稅 0.3% = 0.585%（未含滑價；
  漲跌停無法成交未處理，屬已知限制）。
- 期間最高漲幅：進場後 N 日內最高價相對進場價（扣成本），僅供參考，
  不得混入勝率/平均報酬（舊版把「曾到過 5%」墊高後續報酬，P0-5）。
- 樣本來源：舊「金星時光機」用今天的自選股名單回推歷史金星，
  有選股偏差（P0-7）。既有回推列以「金星訊號 + 時間恰為 13:30:00 +
  評分寫死 85.0」辨識（2026-12-18 查核 signal_history.csv：
  97 筆全中，即時金星時間皆非 13:30:00），標記為「回推」，
  與「即時」樣本分開呈現，預設勝率只算即時樣本。
"""
import csv
import os
import tempfile

import numpy as np
import pandas as pd

PERIODS = [1, 3, 5, 10, 20]
REWARD_COLS = [f"T+{n} 報酬率(%)" for n in PERIODS]
MAX_GAIN_COLS = [f"T+{n} 期間最高漲幅(%)" for n in PERIODS]

FEE_RATE_PCT = 0.1425  # 手續費（買、賣各一次）
TAX_RATE_PCT = 0.3     # 證交稅（賣出）
COST_PCT = round(FEE_RATE_PCT * 2 + TAX_RATE_PCT, 4)  # 0.585

SOURCE_LIVE = "即時"
SOURCE_BACKFILLED = "回推"
TRAP_LABEL = "💀【出貨陷阱】"


def is_backfilled_star(signal_text, dt):
    """辨識舊金星時光機回推列：金星訊號 + 13:30:00 + 評分 85.0。"""
    s = str(signal_text)
    if "多指標共振" not in s and "金星" not in s:
        return False
    if "85.0" not in s:
        return False
    try:
        ts = pd.Timestamp(dt)
    except Exception:
        return False
    return (ts.hour, ts.minute, ts.second) == (13, 30, 0)


def classify_sample_source(df, signal_col="核心訊號", dt_col="日期時間"):
    """回傳每列樣本來源 Series（即時/回推）；已有「樣本來源」欄優先採用。"""
    if "樣本來源" in df.columns:
        src = df["樣本來源"].astype(str).str.strip()
        return src.where(src.isin([SOURCE_LIVE, SOURCE_BACKFILLED]), SOURCE_LIVE)
    return pd.Series(
        [
            SOURCE_BACKFILLED if is_backfilled_star(sig, dt) else SOURCE_LIVE
            for sig, dt in zip(df[signal_col], df[dt_col])
        ],
        index=df.index,
    )


def compute_forward_returns(price_df, trigger_date, periods=PERIODS,
                            cost_pct=COST_PCT):
    """以 T+1 開盤進場計算各期持有報酬與期間最高漲幅。

    price_df：auto_adjust=True 還原序列，index 為日期，含 Open/High/Close。
    回傳 dict：entry_date/entry_price、各期報酬/最高漲幅（未到期為 NaN）、
    matured（每期是否已到期）、pending（尚無次一交易日資料）。
    """
    result = {"entry_date": None, "entry_price": np.nan, "pending": True}
    for n in periods:
        result[f"T+{n} 報酬率(%)"] = np.nan
        result[f"T+{n} 期間最高漲幅(%)"] = np.nan
        result[f"T+{n}_matured"] = False
    if price_df is None or price_df.empty:
        return result
    trigger = pd.Timestamp(trigger_date).date()
    future = price_df[pd.Index(price_df.index).date > trigger]
    if future.empty:
        return result
    entry_price = float(future["Open"].iloc[0])
    if not np.isfinite(entry_price) or entry_price <= 0:
        return result
    result["entry_date"] = pd.Timestamp(future.index[0]).date()
    result["entry_price"] = round(entry_price, 4)
    result["pending"] = False
    for n in periods:
        if len(future) >= n:
            close_n = float(future["Close"].iloc[n - 1])
            high_n = float(future["High"].iloc[:n].max())
            result[f"T+{n} 報酬率(%)"] = round(
                (close_n / entry_price - 1) * 100 - cost_pct, 2)
            result[f"T+{n} 期間最高漲幅(%)"] = round(
                (high_n / entry_price - 1) * 100 - cost_pct, 2)
            result[f"T+{n}_matured"] = True
    return result


def summarize_win_rates(df, signal_col, reward_cols=REWARD_COLS,
                        trap_label=TRAP_LABEL):
    """每訊號 × 每期：樣本數、勝率、平均報酬。

    0 報酬計入分母但不算勝（舊版把 0 改 NaN 排除，P0-5）；
    出貨陷阱以報酬 < 0 為「警示正確」。未到期（NaN）不計入，
    樣本數另行呈現，避免靜默消失（P1-12）。
    """
    rows = []
    for signal_name, group in df.groupby(signal_col):
        for col in reward_cols:
            if col not in group.columns:
                continue
            valid = pd.to_numeric(group[col], errors="coerce").dropna()
            n = len(valid)
            if n == 0:
                rows.append({"訊號": signal_name, "週期": col, "樣本數": 0,
                             "勝率(%)": np.nan, "平均報酬(%)": np.nan})
                continue
            wins = (valid < 0).sum() if signal_name == trap_label else (valid > 0).sum()
            rows.append({
                "訊號": signal_name,
                "週期": col,
                "樣本數": n,
                "勝率(%)": round(wins / n * 100, 1),
                "平均報酬(%)": round(valid.mean(), 2),
            })
    return pd.DataFrame(rows)


def count_bad_csv_lines(path, encoding="utf-8-sig"):
    """計算欄位數與表頭不符的壞列數（不靜默丟棄，P1-12）。"""
    bad = 0
    with open(path, "r", encoding=encoding, newline="") as f:
        reader = csv.reader(f)
        header = next(reader, None)
        if header is None:
            return 0
        width = len(header)
        for row in reader:
            if row and len(row) != width:
                bad += 1
    return bad


def atomic_write_csv(df, path, encoding="utf-8-sig"):
    """暫存檔 + rename 原子寫入，避免寫一半被讀到或競態覆寫（P1-12）。"""
    directory = os.path.dirname(os.path.abspath(path))
    fd, tmp_path = tempfile.mkstemp(dir=directory, suffix=".tmp")
    os.close(fd)
    try:
        df.to_csv(tmp_path, index=False, encoding=encoding)
        os.replace(tmp_path, path)
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
