# ==============================================================================
# 🐎 黑馬雷達：量化回測績效回補引擎（第四批回測可信度修復）
# ==============================================================================
# 修 P0-7：停用「金星時光機」回推（用今天自選股名單回推歷史金星有選股
#   偏差），也不再刪除已移出自選股的歷史紀錄。既有回推列以
#   backtest_core.is_backfilled_star 辨識，標記「樣本來源=回推」分開呈現。
# 修 P1-7：進場改觸發日次一交易日開盤，扣交易成本 0.585%。
# 修 P1-8：進場/出場同取 auto_adjust=True 還原序列，不混未還原觸發價。
# 修 P1-12：signal_history.csv 唯讀原始日誌，永不覆寫；結果原子寫入
#   signal_history_backtest.csv；壞列/被過濾/下載失敗/未到期樣本都計數呈現。
import os
import time

import numpy as np
import pandas as pd
import yfinance as yf

from backtest_core import (
    COST_PCT,
    MAX_GAIN_COLS,
    PERIODS,
    REWARD_COLS,
    SOURCE_BACKFILLED,
    SOURCE_LIVE,
    atomic_write_csv,
    classify_sample_source,
    compute_forward_returns,
    count_bad_csv_lines,
    summarize_win_rates,
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STABLE_EPOCH_DATE = "2026-12-18"   # V46 紀元起點（舊資料封存於 archive/pre-v46-2026-12-18/）
MAX_RETENTION_DAYS = 90            # 分析保留天數（同上）
COOLDOWN_DAYS = 5                  # 同股同訊號冷卻去重


def _clean_sig_tag(x):
    s = str(x)
    if "多指標共振" in s or "金星" in s:
        return "STAR"
    if "強勢突破" in s:
        return "BREAK"
    if "大戶惜售" in s:
        return "HOLD"
    if "出貨陷阱" in s:
        return "TRAP"
    if "深水區潛龍" in s:
        return "DRAGON"
    if "底背離" in s or "背離" in s:
        return "DIV"
    return "OTHER"


def _download_adjusted(pure_sid, cache):
    """下載 auto_adjust=True 還原序列（進場/出場同口徑，P1-8）。"""
    if pure_sid in cache:
        return cache[pure_sid]
    suffixes = (
        [".TWO", ".TW"]
        if pure_sid in ["3595", "7853", "3081"] or len(pure_sid) == 6
        else [".TW", ".TWO"]
    )
    stock_data = pd.DataFrame()
    for sfx in suffixes:
        try:
            tmp = yf.download(f"{pure_sid}{sfx}", period="6mo",
                              progress=False, auto_adjust=True)
            if tmp is not None and not tmp.empty:
                if isinstance(tmp.columns, pd.MultiIndex):
                    tmp.columns = tmp.columns.get_level_values(0)
                stock_data = tmp.dropna(subset=["Close"])
                break
        except Exception:
            continue
    cache[pure_sid] = stock_data
    time.sleep(0.12)
    return stock_data


def run_radar_backtest(log_file=None, output_file=None):
    log_file = log_file or os.path.join(BASE_DIR, "signal_history.csv")
    output_file = output_file or os.path.join(BASE_DIR, "signal_history_backtest.csv")
    if not os.path.exists(log_file):
        print(f"❌ 錯誤：找不到來源檔案【{log_file}】！")
        return

    bad_lines = count_bad_csv_lines(log_file)
    df_raw = pd.read_csv(log_file, encoding="utf-8-sig", on_bad_lines="skip")
    df_raw.columns = [c.strip() for c in df_raw.columns]
    raw_count = len(df_raw)
    print(f"📂 原始日誌 {raw_count} 列（唯讀，不覆寫）；壞列 {bad_lines} 列。")

    for col in ["日期時間", "股票代號", "觸發價格"]:
        if col not in df_raw.columns:
            print(f"❌ 錯誤：缺少必要欄位【{col}】！")
            return

    df = df_raw.copy()
    df["股票代號"] = df["股票代號"].astype(str).str.strip().str.split(".").str[0].str.strip()
    df["觸發價格"] = pd.to_numeric(df["觸發價格"], errors="coerce")
    df["_dt"] = pd.to_datetime(df["日期時間"], errors="coerce")
    before = len(df)
    df = df.dropna(subset=["_dt", "觸發價格", "股票代號"])
    df = df[df["觸發價格"] > 0].sort_values("_dt").reset_index(drop=True)
    invalid_count = before - len(df)

    if df.empty:
        # V46 紀元重置後尚無樣本：寫出新口徑空報表，不讓 NaT 日期運算崩潰
        out = df.drop(columns=["_dt"], errors="ignore").copy()
        out["樣本來源"] = pd.Series(dtype=str)
        for col in REWARD_COLS + MAX_GAIN_COLS:
            out[col] = pd.Series(dtype=float)
        out["進場日期"] = pd.Series(dtype=str)
        out["進場價格"] = pd.Series(dtype=float)
        atomic_write_csv(out, output_file)
        print("📭 目前尚無訊號樣本（V46 紀元重新累積中），已寫出空回測報表。")
        return

    # 分析範圍過濾（只影響報表，不刪原始檔任何一列）
    epoch_dt = pd.to_datetime(STABLE_EPOCH_DATE).date()
    rolling_dt = (df["_dt"].max() - pd.Timedelta(days=MAX_RETENTION_DAYS)).date()
    cutoff = max(epoch_dt, rolling_dt)
    before = len(df)
    df = df[df["_dt"].dt.date >= cutoff].copy()
    out_of_range_count = before - len(df)

    before = len(df)
    if "核心訊號" in df.columns:
        df = df[df["核心訊號"].astype(str).str.contains(
            "強勢突破|大戶惜售|出貨陷阱|深水區潛龍|底背離|背離|多指標共振|金星",
            regex=True)].copy()
    non_signal_count = before - len(df)

    # 樣本來源標記：回推（選股偏差）與即時分開，預設勝率只算即時（P0-7）
    df["樣本來源"] = classify_sample_source(df)

    # 同股同訊號 5 日冷卻去重（分析層，原始檔不動）
    kept, last_trigger = [], {}
    for idx, row in df.iterrows():
        key = (row["股票代號"], _clean_sig_tag(row.get("核心訊號", "")),
               row["樣本來源"])
        t_date = row["_dt"].date()
        if key not in last_trigger or (t_date - last_trigger[key]).days >= COOLDOWN_DAYS:
            kept.append(idx)
            last_trigger[key] = t_date
    cooldown_count = len(df) - len(kept)
    df = df.loc[kept].reset_index(drop=True)

    for col in REWARD_COLS + MAX_GAIN_COLS:
        df[col] = np.nan
    df["進場日期"] = ""
    df["進場價格"] = np.nan

    cache = {}
    pending_count = 0
    download_fail_count = 0
    for idx, row in df.iterrows():
        stock_data = _download_adjusted(str(row["股票代號"]).strip(), cache)
        if stock_data.empty:
            download_fail_count += 1
            continue
        res = compute_forward_returns(stock_data, row["_dt"].date())
        if res["pending"]:
            pending_count += 1
            continue
        df.at[idx, "進場日期"] = str(res["entry_date"])
        df.at[idx, "進場價格"] = res["entry_price"]
        for col in REWARD_COLS + MAX_GAIN_COLS:
            df.at[idx, col] = res[col]

    out = df.drop(columns=["_dt"], errors="ignore").reset_index(drop=True)
    atomic_write_csv(out, output_file)

    print(f"🧾 過濾統計：壞列 {bad_lines}、無效列 {invalid_count}、"
          f"超出分析範圍 {out_of_range_count}、非六大訊號 {non_signal_count}、"
          f"冷卻去重 {cooldown_count}")
    print(f"⏳ 未到期樣本（尚無 T+1 資料）{pending_count} 筆、"
          f"下載失敗 {download_fail_count} 筆，皆保留在報表中計數。")
    print(f"💰 口徑：T+1 開盤進場（還原價），扣成本 {COST_PCT}%；"
          "漲跌停無法成交未處理。")
    for source in (SOURCE_LIVE, SOURCE_BACKFILLED):
        sub = out[out["樣本來源"] == source].copy()
        if sub.empty:
            continue
        sub["_tag"] = sub["核心訊號"].map(_clean_sig_tag)
        summary = summarize_win_rates(sub, "_tag")
        print(f"\n📊 {source}樣本 {len(sub)} 筆"
              + ("（回推有選股偏差，僅供參考）" if source == SOURCE_BACKFILLED else ""))
        print(summary.to_string(index=False))
    print(f"\n🎉 回測報表已原子寫入【{output_file}】（{len(out)} 筆）；"
          "原始日誌未更動。")


if __name__ == "__main__":
    run_radar_backtest()
