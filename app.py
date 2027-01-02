# ==============================================================================
# 秉諺的黑馬雷達 - 網頁儀表板主程式（版本號見 version.py APP_VERSION） 
# ==============================================================================
import os
import re
import json
import time
import datetime
import requests
import pandas as pd
import yfinance as yf
import streamlit as st
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import google.generativeai as genai
import gspread
from oauth2client.service_account import ServiceAccountCredentials
from streamlit_autorefresh import st_autorefresh
import numpy as np

# --- 1. 頂部頁面設定與防禦 ---
from version import APP_VERSION

st.set_page_config(layout="wide", page_title=f"秉諺的黑馬雷達 {APP_VERSION}")

# Linear 設計（純顯示，色票見 .streamlit/config.toml）：
# 近黑 canvas + surface 階梯 + 1px hairline 細邊框，單一薰衣草藍強調色；
# 漲跌紅綠是台股語意色，不受主題影響（--stock-up / --stock-down 保留原色）。
st.markdown("""<style>
:root {
  --linear-canvas: #010102;
  --linear-surface-1: #0f1011;
  --linear-surface-2: #141516;
  --linear-surface-3: #18191a;
  --linear-hairline: #23252a;
  --linear-hairline-strong: #34343a;
  --linear-ink: #f7f8f8;
  --linear-ink-muted: #d0d6e0;
  --linear-ink-subtle: #8a8f98;
  --linear-primary: #5e6ad2;
  --linear-primary-hover: #828fff;
  --linear-primary-hover-bg: #525fd0;
  --linear-primary-focus: #5e69d1;
  --stock-up: #f87171;
  --stock-down: #4ade80;
}
html, body, .stApp {
  font-family: Inter, "SF Pro Display", -apple-system, system-ui, "Segoe UI",
    Roboto, "PingFang TC", "Microsoft JhengHei", sans-serif;
}
.stApp {background-color: var(--linear-canvas); color: var(--linear-ink);}
.block-container {padding-top: 2.5rem; padding-bottom: 2rem;}
.block-container h1, .block-container h2, .block-container h3 {
  color: var(--linear-ink); font-weight: 600; letter-spacing: -0.02em;
}
.block-container h3 {margin-top: 0.6rem; margin-bottom: 0.4rem;}
.block-container hr {margin: 0.7rem 0; border-color: var(--linear-hairline);}
.block-container a {color: var(--linear-primary-hover);}
::selection {background: rgba(94, 106, 210, 0.35);}
/* 側欄：surface-1 面 + 右側 hairline；收合鈕保持清楚可點 */
[data-testid="stSidebar"] {
  background-color: var(--linear-surface-1);
  border-right: 1px solid var(--linear-hairline);
}
[data-testid="stSidebarCollapsedControl"], [data-testid="collapsedControl"] {
  background-color: var(--linear-surface-2);
  border: 1px solid var(--linear-hairline-strong);
  border-radius: 8px; color: var(--linear-ink); opacity: 1;
}
/* 卡片感：摺疊區塊 / 指標 / 表格一律 surface-1 + hairline + 12px 圓角 */
[data-testid="stExpander"] {margin-bottom: 0.35rem;}
[data-testid="stSidebar"] [data-testid="stExpander"] {margin-bottom: 0.25rem;}
[data-testid="stExpander"] details {
  background-color: var(--linear-surface-1);
  border: 1px solid var(--linear-hairline); border-radius: 12px;
}
[data-testid="stExpander"] summary {font-size: 15px; font-weight: 600; color: var(--linear-ink); min-height: 2.6rem;}
[data-testid="stExpander"] summary svg {width: 22px; height: 22px; flex: none;}
[data-testid="stMetric"] {
  background-color: var(--linear-surface-1);
  border: 1px solid var(--linear-hairline); border-radius: 12px;
  padding: 12px 16px;
}
[data-testid="stDataFrame"] {
  border: 1px solid var(--linear-hairline); border-radius: 12px;
}
[data-testid="stCaptionContainer"] p, .stCaption p {color: var(--linear-ink-muted) !important; font-size: 0.92rem !important; line-height: 1.55;}
/* 按鈕 / 輸入：8px 圓角、hairline 邊框，強調色只用在主按鈕與 focus */
.stButton > button, .stDownloadButton > button {
  border: 1px solid var(--linear-hairline-strong); border-radius: 8px;
  background-color: var(--linear-surface-1); color: var(--linear-ink);
  font-weight: 500; padding: 8px 14px;
}
.stButton > button:hover, .stDownloadButton > button:hover {
  border-color: var(--linear-primary); color: var(--linear-ink);
}
.stButton > button[kind="primary"], .stDownloadButton > button[kind="primary"],
.stButton > button[data-testid="stBaseButton-primary"],
.stDownloadButton > button[data-testid="stBaseButton-primary"] {
  background-color: var(--linear-primary); border-color: var(--linear-primary); color: #ffffff;
}
.stButton > button[kind="primary"]:hover, .stDownloadButton > button[kind="primary"]:hover,
.stButton > button[data-testid="stBaseButton-primary"]:hover,
.stDownloadButton > button[data-testid="stBaseButton-primary"]:hover {
  background-color: var(--linear-primary-hover-bg); border-color: var(--linear-primary-hover-bg); color: #ffffff;
}
.stTextInput input, .stNumberInput input, .stTextArea textarea {border-radius: 8px;}
button:focus-visible, input:focus-visible, textarea:focus-visible, summary:focus-visible {
  outline: 2px solid var(--linear-primary-focus); outline-offset: 1px;
}
[data-baseweb="tab-highlight"] {background-color: var(--linear-primary);}
@media (max-width: 640px) {
  .block-container {padding-left: 0.7rem; padding-right: 0.7rem; max-width: 100%;}
  [data-testid="stExpander"] summary {font-size: 14px;}
  [data-testid="stMetric"] {padding: 8px 12px;}
}
</style>""", unsafe_allow_html=True)

# 背景自動刷新改在 tw_time 匯入後設定（見下方全域時間判定處）：
# 盤中每 5 分鐘刷新，盤後完全停止；側欄開關可關閉（見下方全域時間判定處）。

# 安全讀取邏輯：優先讀取 Secrets，若無則報錯
GEMINI_API_KEY = st.secrets.get("GEMINI_API_KEY") or os.environ.get("GEMINI_API_KEY")

if not GEMINI_API_KEY:
    st.error("❌ 偵測不到 API 金鑰！請至 Streamlit Cloud Secrets 設定 'GEMINI_API_KEY'")
    # 錯誤狀態保留 5 分鐘自動重試（Secrets 補好後不用手動重新整理；
    # 此頁尚未渲染側欄開關，不受開關控制）
    st_autorefresh(interval=300000, key="f5_refresh_error_retry")
    st.stop()
else:
    genai.configure(api_key=GEMINI_API_KEY)

# ==============================================================================
# ☁️ 【V43.0 終極永久雲端資料庫引擎】：自選股 (watchlist) + 產業百科 (industry_db) 雙軌自動上雲
# ==============================================================================
WATCHLIST_CLOUD_KEY = "__WATCHLIST_DATA__"
DICT_FILE = "watchlist.json"
INDUSTRY_DB_FILE = "industry_db.json"
# 雲端同步核心（合併 / tombstone 刪除紀錄 / 安全寫入）抽到 cloud_sync.py，可獨立測試
# --- 本機模組熱重載防護（2026-12-18 hotfix）---
# Streamlit Cloud 部署新版時 app.py 會先更新重跑，但 sys.modules 裡的
# tw_time/signals/backtest_core/cloud_sync 可能還是舊版快取，新 app.py
# 匯入舊模組沒有的函式就會跳 ImportError 紅字（PR #5 合併後實際發生）。
# 這裡在 from-import 前比對來源檔戳記（mtime+size）：模組已載入但戳記
# 對不上（舊快取無戳記也算）就強制 reload；戳記相同不重跑，避免每次
# rerun 都重新執行模組。四個模組皆無 Streamlit 依賴、頂層只有常數，
# reload 無副作用。
import importlib as _importlib
import sys as _sys


def _ensure_fresh_local_module(_name):
    _base = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd()
    try:
        _st = os.stat(os.path.join(_base, _name + ".py"))
        _stamp = (_st.st_mtime_ns, _st.st_size)
    except OSError:
        _stamp = None
    _module = _sys.modules.get(_name)
    if _module is None:
        _importlib.invalidate_caches()
        _module = _importlib.import_module(_name)
    elif getattr(_module, "_stock_lab_source_stamp", None) != _stamp:
        _importlib.invalidate_caches()
        _module = _importlib.reload(_module)
    try:
        _module._stock_lab_source_stamp = _stamp
    except Exception:
        pass
    return _module


for _local_module in ("tw_time", "signals", "backtest_core", "cloud_sync", "signal_log", "perf_cache", "version", "ticker_map", "data_layer", "validation", "finmind_data", "ai_cache"):
    _ensure_fresh_local_module(_local_module)
del _local_module

from tw_time import (
    apply_ohlcv_row,
    autorefresh_interval_ms,
    autorefresh_limit,
    is_market_open,
    cache_ttl_seconds,
    decide_kline_action,
    has_opened_today,
    intraday_has_today,
    is_trading_hours as _is_trading_hours_tw,
    now_tw,
    today_tw,
)
from signals import (
    check_bull_resonance_signal,
    decide_signal,
    detect_divergence,
    detect_double_patterns,
    detect_rounded_patterns,
    detect_consolidation_patterns,
    detect_granville_signals,
    indicator_summary,
    signal_tags,
    granville_annotation,
    flow_score,
    golden_star_series,
    detect_dragon_support,
    select_top_buy_candidates,
    split_candidates,
    volume_flow,
)
from data_layer import calculate_composite_score, calculate_structural_support, find_downside_support, risk_reward, staged_entry
from ticker_map import suffix_candidates, ticker_candidates
from backtest_core import (
    COST_PCT as BACKTEST_COST_PCT,
    SOURCE_BACKFILLED,
    SOURCE_LIVE,
    classify_sample_source,
    summarize_win_rates,
)
from validation import performance_check, walk_forward_validation
from finmind_data import build_search_links, fetch_institutional, fetch_month_revenue
from ai_cache import AI_CALL_TIMEOUT, AI_TOTAL_TIMEOUT, AITimeoutError, call_ai_with_timeout, encyclopedia_fresh, encyclopedia_guard, encyclopedia_result_for, format_ai_error, is_quota_error, parse_ai_json, record_encyclopedia_result, report_fingerprint, rule_template_report, should_reuse
from cloud_sync import (
    empty_state as _empty_sync_state,
    load_local_tombstones,
    merge_states,
    parse_records,
    save_local_tombstones,
    write_state,
)
from perf_cache import (
    TTLCache,
    get_session_cached,
    invalidate_session_cached,
)
from signal_log import (
    SIGNAL_HISTORY_PATH,
    load_elite,
    log_signal_to_csv as _log_signal_to_csv,
    send_discord as _send_discord,
)

# webhook 先讀 Streamlit Secrets，再 fallback 環境變數（修 P1-15）
try:
    DEFAULT_DISCORD_WEBHOOK = st.secrets.get("DISCORD_WEBHOOK", "") or ""
except Exception:
    DEFAULT_DISCORD_WEBHOOK = ""
if not DEFAULT_DISCORD_WEBHOOK:
    DEFAULT_DISCORD_WEBHOOK = os.environ.get("DISCORD_WEBHOOK") or ""

# FinMind token 可選（唯讀顯示三大法人）：Secrets 優先、環境變數 fallback；
# 沒設定也能用（未註冊約 300 次/小時，註冊 token 約 600 次/小時）
try:
    FINMIND_TOKEN = st.secrets.get("FINMIND_TOKEN", "") or ""
except Exception:
    FINMIND_TOKEN = ""
if not FINMIND_TOKEN:
    FINMIND_TOKEN = os.environ.get("FINMIND_TOKEN") or ""
_FINMIND_CACHE = TTLCache()


def get_finmind_institutional(clean_sid):
    """三大法人買賣超唯讀顯示（FinMind）：成功快取 1 小時、失敗 60 秒。

    不進評分/掃描/推播/紀錄，不改變 V46 訊號定義。資料平日約 20:00
    更新，盤中看到的多為前一交易日，卡片會標資料日期。
    """
    return _FINMIND_CACHE.get_or_fetch(
        ("finmind", clean_sid, today_tw().isoformat()),
        lambda: fetch_institutional(clean_sid, token=FINMIND_TOKEN,
                                    today=today_tw()),
        success_ttl=3600, failure_ttl=60,
        is_success=lambda v: bool(v and v.get("ok")),
    )


def get_finmind_month_revenue(clean_sid):
    """月營收唯讀顯示：以日期為快取鍵、成功快取 6 小時（每日自動更新）。"""
    return _FINMIND_CACHE.get_or_fetch(
        ("finmind_revenue", clean_sid, today_tw().isoformat()),
        lambda: fetch_month_revenue(clean_sid, token=FINMIND_TOKEN,
                                    today=today_tw()),
        success_ttl=6 * 3600, failure_ttl=60,
        is_success=lambda v: bool(v and v.get("ok")),
    )

# --- 2. 全域時間與看盤時段判定（台灣時間，修 P0-3） ---
now = now_tw()
is_weekday = now.weekday() < 5
is_trading_hours = _is_trading_hours_tw(now)

# --- 背景自動刷新 ---
# 盤中每 5 分鐘觸發 rerun 抓最新數據（不觸發 AI）。盤前／盤後／週末／
# 假日完全不呼叫 st_autorefresh、不掛計時器，開著的頁面不會自己重跑
# 打斷閱讀；隔日開盤需手動重新整理或重開頁面才恢復盤中節奏。
# 側欄開關（下方渲染，狀態存 session_state）關閉時同樣完全不刷新；
# 這裡先讀 session_state，開關切換觸發 rerun 後即生效。
if "auto_refresh_enabled" not in st.session_state:
    st.session_state["auto_refresh_enabled"] = True
_refresh_interval = autorefresh_interval_ms(
    now, enabled=st.session_state["auto_refresh_enabled"]
)
count = (
    st_autorefresh(
        interval=_refresh_interval,
        # 下一次刷新若跨過收盤，用 limit 擋下，收盤後不多跳一次
        limit=autorefresh_limit(
            now, enabled=st.session_state["auto_refresh_enabled"]
        ),
        key="f5_refresh",
    )
    if _refresh_interval is not None
    else 0
)

DEFAULT_STOCKS = {
    # === 半導體與先進封測 (核心戰略區) ===
    "2330": "台積電",
    "2454": "聯發科",  
    "8299": "群聯",    
    "6147": "頎邦",    
    "3711": "日月光投控",
    "2449": "京元電子",
    "6770": "力積電",
    "6510": "精測",
    "6849": "奇鼎",
    "5297": "廣化",
    "7853": "政美應用",
    "3595": "山太士",
    
    # === AI 伺服器、散熱與電源 (大型權值區) ===
    "2317": "鴻海",    
    "2382": "廣達",
    "3231": "緯創",
    "2376": "技嘉",
    "2308": "台達電",  
    "3017": "奇鋐",
    "3324": "雙鴻",
    "2377": "微星",    
    
    # === 網通、CPO 與 光通訊 (強勢題材區) ===
    "2345": "智邦",
    "3450": "聯鈞",
    "3363": "上詮",
    "6442": "光聖",
    "6451": "訊芯-KY",
    "3163": "波若威",
    "4979": "華星光",
    "3081": "聯亞",
    "2455": "全新",
    
    # === 高階 PCB、零組件與 AI 機器人 ===
    "3533": "嘉澤",
    "2059": "川湖",
    "2359": "所羅門",
    "2327": "國巨",    
    "3037": "欣興",
    "4958": "臻鼎-KY",
    "3715": "定穎投控", 
    "1815": "富喬",
    "2486": "一銓",
    "6282": "康舒",
    
    # === 機電與綠能 (政策循環新板塊) ===
    "1504": "東元",
    "6477": "安集",

    # === 航太國防與智慧軍工 (戰略自主區) ===
    "2634": "漢翔",    
    
    # === 面板、傳產與原物料 (轉機防禦區) ===
    "2002": "中鋼",    
    "2408": "南亞科",
    "2409": "友達",    
    "3714": "富采",
    "1303": "南亞",    
    "2105": "正新",    
    "1802": "台玻",
    "9921": "巨大"     
}

def get_google_sheet():
    """建立 Google Sheets 連線"""
    creds_dict = json.loads(st.secrets["GSPREAD_JSON"])
    scope = ['https://spreadsheets.google.com/feeds', 'https://www.googleapis.com/auth/drive']
    creds = ServiceAccountCredentials.from_json_keyfile_dict(creds_dict, scope)
    client = gspread.authorize(creds)
    # 讀寫逾時保護：Sheets 卡住時不要讓頁面無限 Running（2026-12-26 百科卡死）
    if hasattr(client, "set_timeout"):
        client.set_timeout(30)
    return client.open_by_url(st.secrets["SHEET_URL"]).sheet1

_CLOUD_STATE_CACHE_KEY = "_cloud_state_cache"


def _load_cloud_state(use_cache=False):
    """讀雲端現況（含刪除紀錄 tombstone）；連不上回傳 (None, 本地備援狀態)。

    use_cache=True（讀取路徑）：同一 session 內 300 秒不重複
    get_all_records，讀取失敗只短快取 60 秒（修 P1-17）。
    寫入路徑（sync_all_to_cloud）維持預設 False，永遠先重讀雲端
    合併，tombstone/合併語意不被快取破壞；同步後主動失效快取。
    """
    if use_cache:
        return get_session_cached(
            st.session_state, _CLOUD_STATE_CACHE_KEY,
            lambda: _load_cloud_state_fresh(),
            success_ttl=300, failure_ttl=60,
            is_success=lambda r: r[0] is not None,
        )
    return _load_cloud_state_fresh()


def _load_cloud_state_fresh():
    local_del_wl, local_del_ind = load_local_tombstones()
    try:
        sheet = get_google_sheet()
        state = parse_records(sheet.get_all_records())
    except Exception as e:
        print(f"讀取雲端試算表失敗，改用本地備份: {e}")
        state = _empty_sync_state()
        state["deleted_watchlist"] = local_del_wl
        state["deleted_industry"] = local_del_ind
        return None, state
    state["deleted_watchlist"] |= local_del_wl
    state["deleted_industry"] |= local_del_ind
    for sid in state["deleted_watchlist"]:
        state["watchlist"].pop(sid, None)
    for sid in state["deleted_industry"]:
        state["industry"].pop(sid, None)
    return sheet, state

def _write_local_sync_files(state):
    """把合併後狀態寫回本地暫存檔與刪除紀錄。"""
    with open(DICT_FILE, "w", encoding="utf-8") as f:
        json.dump(state["watchlist"], f, ensure_ascii=False, indent=4)
    with open(INDUSTRY_DB_FILE, "w", encoding="utf-8") as f:
        json.dump(state["industry"], f, ensure_ascii=False, indent=4)
    save_local_tombstones(state["deleted_watchlist"], state["deleted_industry"])

def sync_all_to_cloud(industry_db_dict, watchlist_dict=None, deleted_watchlist=(), deleted_industry=(), added_watchlist=(), updated_industry=()):
    """將產業百科與自選股同步到 Google Sheets。

    資料安全原則：寫入前先重讀雲端合併（舊 session 不會洗掉新資料）、
    永不先清空整張表、刪除以 tombstone 保存不會復活。
    deleted_* 為本次明確刪除，added_watchlist / updated_industry 為本次
    明確新增或更新（重新加入時移除 tombstone）。
    """
    try:
        clean_db = {str(k): v for k, v in industry_db_dict.items() if str(k) != WATCHLIST_CLOUD_KEY}

        if watchlist_dict is not None:
            pure_wl = {str(k): v for k, v in watchlist_dict.items() if "(⚡雷達)" not in str(v)}
        elif os.path.exists(DICT_FILE):
            with open(DICT_FILE, "r", encoding="utf-8") as f:
                pure_wl = json.load(f)
        else:
            pure_wl = DEFAULT_STOCKS.copy()

        sheet, cloud_state = _load_cloud_state()
        merged = merge_states(
            cloud_state,
            incoming_watchlist=pure_wl,
            incoming_industry=clean_db,
            deleted_watchlist=deleted_watchlist,
            deleted_industry=deleted_industry,
            added_watchlist=added_watchlist,
            updated_industry=updated_industry,
        )

        if sheet is None:
            # 雲端連不上：只寫本地（含刪除紀錄），下次連上再合併上雲
            _write_local_sync_files(merged)
            invalidate_session_cached(st.session_state, _CLOUD_STATE_CACHE_KEY)
            return False

        write_state(sheet, merged)
        _write_local_sync_files(merged)
        # 寫入後失效讀取快取，下次讀取拿到合併後最新狀態（修 P1-17）
        invalidate_session_cached(st.session_state, _CLOUD_STATE_CACHE_KEY)
        return True
    except Exception as e:
        print(f"雲端同步寫入失敗: {e}")
        return False

def load_cloud_master_data():
    """從 Google Sheets 讀取自選股與產業百科，與本地百科合併（刪除紀錄優先）。"""
    _, state = _load_cloud_state(use_cache=True)

    local_db = {}
    if os.path.exists(INDUSTRY_DB_FILE):
        try:
            with open(INDUSTRY_DB_FILE, "r", encoding="utf-8") as f:
                local_db = json.load(f)
        except Exception:
            pass
    merged_db = {**local_db, **state["industry"]}
    for sid in state["deleted_industry"]:
        merged_db.pop(sid, None)

    if merged_db != local_db:
        try:
            with open(INDUSTRY_DB_FILE, "w", encoding="utf-8") as f:
                json.dump(merged_db, f, ensure_ascii=False, indent=4)
        except Exception:
            pass

    return state["watchlist"], merged_db

def count_watchlist_and_radar(stocks):
    """分開計數自選與雷達精英臨時檔（純顯示）。

    load_stock_dict 會把不在自選的雷達精英併入同一清單並標「(⚡雷達)」，
    顯示檔數時不能把臨時檔算成自選；清單本身與掃描範圍不變。
    """
    radar = sum(1 for name in stocks.values() if "(⚡雷達)" in str(name))
    return len(stocks) - radar, radar

def load_industry_db():
    _, merged_db = load_cloud_master_data()
    return merged_db

def migrate_local_to_cloud():
    """雙向智慧合併同步：將本地與雲端資料取聯集後寫回 Google Sheets，絕不誤刪新資料！"""
    _, merged_db = load_cloud_master_data()
    current_wl = st.session_state['STOCK_DICT'] if 'STOCK_DICT' in st.session_state else load_stock_dict()
    if sync_all_to_cloud(merged_db, current_wl):
        _wl_count, _radar_count = count_watchlist_and_radar(current_wl)
        _radar_note = f"（雷達臨時 {_radar_count} 檔不計入自選）" if _radar_count else ""
        st.success(f"✅ 雙向智慧同步完成！雲端已永久保存 {_wl_count} 檔自選股{_radar_note}與 {len(merged_db)} 筆 AI 百科！")
    else:
        st.error("❌ 雲端同步失敗，請檢查 Secrets 設定。")


# ==============================================================================
# 🎯【葛蘭碧八大法則：核心量化判斷引擎】
# ==============================================================================
# ==============================================================================
# 🧬 【K 線型態雙胞胎檢索引擎 (Time-Series Similarity Search)】
# ==============================================================================
def find_kline_twins_with_data(target_sid, candidate_tickers, window=20, lag_days=0, top_n=5):
    try:
        all_symbols = list(set([target_sid] + candidate_tickers))
        raw_data = yf.download(all_symbols, period="3mo", group_by="column", progress=False, threads=True)
        
        if raw_data.empty or 'Close' not in raw_data:
            return [], None, {}, None

        close_df = raw_data['Close'].dropna(how='all', axis=1)
        vol_df = raw_data['Volume'].dropna(how='all', axis=1)

        if target_sid not in close_df.columns or len(close_df) < (window + lag_days):
            return [], None, {}, None

        if lag_days > 0:
            target_series = close_df[target_sid].iloc[-(window + lag_days) : -lag_days]
        else:
            target_series = close_df[target_sid].iloc[-window:]

        t_std = target_series.std()
        if t_std == 0 or np.isnan(t_std):
            return [], None, {}, None
        target_norm = (target_series.values - target_series.mean()) / t_std

        recent_closes = close_df.iloc[-window:]
        recent_vols = vol_df.iloc[-5:].mean() / 1000.0  
        ma60_series = close_df.iloc[-60:].mean()        

        results = []
        twins_norm_dict = {}

        for sym in recent_closes.columns:
            if sym == target_sid:
                continue
            
            if recent_vols.get(sym, 0) < 800:
                continue
                
            cand_series = recent_closes[sym].dropna()
            if len(cand_series) < window:
                continue

            cur_price = float(cand_series.iloc[-1])
            ma60_val = float(ma60_series.get(sym, cur_price))

            if cur_price < ma60_val:
                continue

            c_std = cand_series.std()
            if c_std == 0 or np.isnan(c_std):
                continue
            cand_norm = (cand_series.values - cand_series.mean()) / c_std
            
            corr = float(np.corrcoef(target_norm, cand_norm)[0, 1])
            # 過濾條件 3：僅保留相似度 > 0.85 (85% 以上高度神似) 的標的
            if corr >= 0.85:
                similarity_pct = round(corr * 100, 1)
                results.append({
                    "symbol": sym,
                    "similarity": similarity_pct,
                    "price": round(cur_price, 2),
                    "vol_ma5": int(recent_vols.get(sym, 0)),
                    "ma60_buffer": round(((cur_price - ma60_val) / ma60_val) * 100, 1)
                })
                twins_norm_dict[sym] = cand_norm

        results.sort(key=lambda x: x["similarity"], reverse=True)
        top_results = results[:top_n]
        
        # 過濾掉沒進前幾名的標準化數據
        filtered_twins_norm = {k: v for k, v in twins_norm_dict.items() if k in [item["symbol"] for item in top_results]}

        return top_results, target_norm, filtered_twins_norm, close_df
    except Exception:
        return [], None, {}, None

# ==============================================================================
# 🤖 AI 產業百科生成引擎
# ==============================================================================
def generate_ai_insights(company_name, summary):
    """自適應驗證版：自動抓取該 API Key 真正開通的模型，絕不盲目硬塞造成 404"""
    match = re.match(r'^([A-Za-z0-9]+)(?:\s*\((.*?)\))?', company_name.strip())
    ticker = match.group(1) if match else company_name
    pure_name = match.group(2) if match and match.group(2) else company_name

    prompt = f"""
    {summary}
    [目標企業]: {pure_name} (代號: {ticker})
    [要求]: 僅輸出 JSON，若查無資料，Value 請填入「【資料不足，無法確認】」，competitors 請填 []。
    """
    source_url = f"https://www.google.com/search?q=台股+{ticker}+{pure_name}+產業分析"

    # 省額度：先直接試 flash，不每次 list_models（多一次 API 呼叫）；
    # 只有模型不存在（404）才列清單找替代。
    run_list = ['gemini-2.5-flash']

    last_err = ""
    _ai_deadline = time.monotonic() + AI_TOTAL_TIMEOUT  # 跨模型共用總時限 120 秒
    for model_name in run_list:
        try:
            model = genai.GenerativeModel(
                model_name=model_name,
                # 百科多欄位 JSON 需足夠輸出空間，800 tokens 易截斷（2026-12-22 2308 失敗）
                generation_config={"response_mime_type": "application/json", "max_output_tokens": 2048, "temperature": 0.2}
            )
            _remaining = _ai_deadline - time.monotonic()
            if _remaining <= 0:
                raise AITimeoutError(f"AI 呼叫總時限 {AI_TOTAL_TIMEOUT} 秒已到，未寫入，可稍後再試")
            response = call_ai_with_timeout(
                lambda t: model.generate_content(
                    prompt, request_options={"timeout": t}),
                per_attempt_timeout=min(AI_CALL_TIMEOUT, _remaining),
                total_timeout=_remaining)
            ai_dict = parse_ai_json(response.text)
            if ai_dict is None:
                raise ValueError("AI 百科 JSON 解析失敗（內容截斷或格式錯誤），已取消寫入")
            ai_dict['source_url'] = source_url
            return ai_dict
        except Exception as e:
            last_err = format_ai_error(model_name, e)
            # 逾時/額度都不重試：逾時原呼叫可能仍耗額度，429 重試只會洗額度
            if isinstance(e, AITimeoutError) or is_quota_error(e):
                break
            if ("404" in last_err or "not found" in last_err.lower()) and len(run_list) == 1:
                try:
                    _models = call_ai_with_timeout(
                        lambda t: list(genai.list_models()),
                        per_attempt_timeout=30,
                        total_timeout=max(1, _ai_deadline - time.monotonic()))
                    run_list += [m.name.replace("models/", "") for m in _models
                                 if 'generateContent' in m.supported_generation_methods][:2]
                    continue
                except Exception:
                    pass
            break

    return {
        "company_brief": f"⚠️ 解析中斷: {last_err}", 
        "overview": "【資料不足，無法確認】", 
        "value_chain": "【資料不足，無法確認】", 
        "competitors": [], 
        "drivers": "【資料不足，無法確認】",
        "source_url": source_url
    }

# ==============================================================================
# 📊 量能流向卡（修 P1-2：正規化流向比，非三大法人買賣超）
# ==============================================================================
def get_volume_flow_card(df):
    f5 = volume_flow(df, days=5)
    f10 = volume_flow(df, days=10)
    if f5["is_inflow"]:
        status, card, note = "🚀 【量能強流入】", "success", "近 5 日漲日量明顯大於跌日量，量能偏多。"
    elif f5["is_outflow"]:
        status, card, note = "⚠️ 【量能強流出・倒貨型態】", "error", "近 5 日跌日量明顯大於漲日量，拉高不宜盲目追進。"
    else:
        status, card, note = "⚖️ 【量能流向溫和】", "info", "近 5 日漲跌日量能接近，無明顯方向。"
    return {
        "status": "success",
        "inst_status": status,
        "inst_card_type": card,
        "net_buy_5d": f"流向比 {f5['ratio'] * 100:+.0f}%（淨量能差 {f5['net']:+.0f} 張）",
        "net_buy_10d": f"流向比 {f10['ratio'] * 100:+.0f}%（淨量能差 {f10['net']:+.0f} 張）",
        "major_force_status": note,
        "flow_ratio": f5["ratio"],
        "is_outflow": f5["is_outflow"],
    }

# ==============================================================================
# 🎨 【V41.0 美式機構級暗色交易卡片渲染器】
# ==============================================================================
def custom_diagnostic_card(title, text, card_type="info"):
    theme_colors = {
        "success": {"border": "#10b981", "title_color": "#34d399"},
        "warning": {"border": "#f59e0b", "title_color": "#fbbf24"},
        "error":   {"border": "#ef4444", "title_color": "#f87171"},
        "info":    {"border": "#5e6ad2", "title_color": "#828fff"}
    }
    cfg = theme_colors.get(card_type, theme_colors["info"])
    
    html_str = f"""
    <div style="background-color: #141516; 
                border-left: 6px solid {cfg['border']}; 
                border-top: 1px solid #23252a; 
                border-right: 1px solid #23252a; 
                border-bottom: 1px solid #23252a; 
                padding: 12px 16px; 
                border-radius: 8px; 
                margin-bottom: 10px; 
                white-space: pre-line; 
                box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.1), 0 2px 4px -1px rgba(0, 0, 0, 0.06);">
        <h4 style="color: {cfg['title_color']}; margin: 0 0 6px 0; font-size: 19px; font-weight: 900; display: flex; align-items: center; gap: 6px;">
            {title}
        </h4>
        <div style="color: #f7f8f8; margin: 0; font-size: 15px; line-height: 1.6; font-family: 'Microsoft JhengHei', sans-serif;">
            {text}
        </div>
    </div>
    """
    st.markdown(html_str, unsafe_allow_html=True)

# --- 全市場母體資料庫 ---
def load_full_market():
    for fname in ["full_market_dict.json", "stock_dict.json"]:
        if os.path.exists(fname):
            try:
                with open(fname, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception as e:
                print(f"讀取 {fname} 失敗: {e}")
    return {}

# --- 永久資料庫讀寫 (V43.0 自動雲端持久化版) ---
def load_stock_dict():
    """讀自選股：本地檔 + 雲端合併，刪除紀錄優先；預設名單只在首次初始化種入。"""
    def _formatted(sid, name):
        pure_name = str(name).replace(str(sid), "").replace("台股代號", "").replace("(", "").replace(")", "").strip()
        return f"{sid} ({pure_name})"

    _, cloud_state = _load_cloud_state(use_cache=True)
    cloud_wl = cloud_state["watchlist"]
    deleted = cloud_state["deleted_watchlist"]

    local_data = None
    if os.path.exists(DICT_FILE):
        try:
            with open(DICT_FILE, "r", encoding="utf-8") as f:
                saved_data = json.load(f)
            if isinstance(saved_data, dict):
                local_data = saved_data
        except Exception as e:
            print(f"讀取 {DICT_FILE} 失敗: {e}")

    # 首次初始化（本地無檔、雲端無名單、也沒有刪除紀錄）才種入預設名單，
    # 之後刪掉預設股不會再被塞回來。
    first_init = local_data is None and not cloud_wl and not deleted
    current_data = {}
    if first_init:
        current_data = {k: _formatted(k, v) for k, v in DEFAULT_STOCKS.items()}
    if local_data:
        for k, v in local_data.items():
            current_data[str(k)] = _formatted(k, v)
    for k, v in cloud_wl.items():
        current_data[str(k)] = _formatted(k, v)
    for sid in deleted:
        current_data.pop(sid, None)

    # radar_elite 含日期，過期名單不載入（修 P1-14）；路徑以 BASE_DIR 為準（P1-13）
    radar_stocks, _elite_date, _elite_stale = load_elite(today_tw().strftime("%Y-%m-%d"))
    if not _elite_stale:
      for clean_r_sid, sname in radar_stocks.items():
        if clean_r_sid not in current_data and clean_r_sid not in deleted:
          current_data[clean_r_sid] = f"{_formatted(clean_r_sid, sname)} (⚡雷達)"

    return current_data

def save_stock_dict(data, deleted_sids=(), added_sids=()):
    """新增或移除自選股時同步本地與雲端；刪除/新增要明確標示，刪除才不會復活。"""
    try:
        pure_data = {str(k): v for k, v in data.items() if "(⚡雷達)" not in str(v)}
        current_db = st.session_state['INDUSTRY_DB'] if 'INDUSTRY_DB' in st.session_state else load_industry_db()
        return sync_all_to_cloud(
            current_db,
            pure_data,
            deleted_watchlist=deleted_sids,
            added_watchlist=added_sids,
        )
    except Exception as e:
        print(f"儲存 {DICT_FILE} 失敗: {e}")
        return False

# 💥 【V34.2 升級：富文本量化回測記錄器】共用 signal_log（csv 跳脫/去重/純代號，修 P1-11）
def log_signal_to_csv(sid, sname, price, embed):
    return _log_signal_to_csv(sid, sname, price, embed)

if 'STOCK_DICT' not in st.session_state:
    st.session_state['STOCK_DICT'] = load_stock_dict()

if 'INDUSTRY_DB' not in st.session_state:
    st.session_state['INDUSTRY_DB'] = load_industry_db()

STOCK_DICT = st.session_state['STOCK_DICT']
INDUSTRY_DB = st.session_state['INDUSTRY_DB']

# ==============================================================================
# --- 🏢 百科生成模組 (具備 429 配額超標與異常中斷防禦機制) ---
# ==============================================================================
def auto_update_industry_db(sid, on_stage=None):
    sid = str(sid).strip()
    if on_stage:
        on_stage("📖 正在讀取雲端百科…", 20)
    _, db = load_cloud_master_data()
    # 省 token：今天已更新過的百科直接重用，不再呼叫 AI
    if encyclopedia_fresh(db.get(sid), today_tw().isoformat()):
        return True, "今日已更新，未消耗 AI 額度"
    
    current_dict = st.session_state.get('STOCK_DICT', STOCK_DICT)
    company_name = current_dict.get(sid, f"台股代號 {sid}")
    
    prompt_context = "請提供以下台股公司的產業分析 (JSON格式: company_brief, overview, value_chain, competitors, drivers)。"
    if on_stage:
        on_stage("🤖 正在呼叫 AI 生成（最久約 2 分鐘，逾時停止等待）…", 50)
    ai_data = generate_ai_insights(company_name, prompt_context)
    
    if not ai_data or not isinstance(ai_data, dict):
        return False, "⚠️ AI 引擎無回應或未回傳有效字典資料"

    brief_text = str(ai_data.get("company_brief", "")).strip()
    overview_text = str(ai_data.get("overview", "")).strip()

    # 🛡️ 核心防禦濾網：嚴格阻絕任何報錯文字、429 配額超標與中斷訊息寫入資料庫
    has_error_pattern = (
        brief_text.startswith("⚠️") 
        or "429" in brief_text 
        or "quota" in brief_text.lower()
        or "exceeded" in brief_text.lower()
        or overview_text == "【資料不足，無法確認】" and brief_text == ""
    )

    if not has_error_pattern and len(brief_text) > 10:
        _old_entry = db.get(sid)
        db[sid] = {
            "name": company_name,
            "company_brief": ai_data.get("company_brief", ""),
            "overview": ai_data.get("overview", ""),
            "value_chain": ai_data.get("value_chain", ""),
            "competitors": ai_data.get("competitors", []),
            "drivers": ai_data.get("drivers", ""),
            "source_url": ai_data.get("source_url", ""),
            "last_updated": today_tw().isoformat()
        }
        
        # 雙向同步至 Google Sheets 與本地 JSON；寫入結果必須確認，
        # 失敗不假裝成功（2026-12-26 前忽略回傳值，成功後可能消失）
        if on_stage:
            on_stage("💾 正在寫入雲端…", 85)
        if not sync_all_to_cloud(db, current_dict, updated_industry=[sid]):
            # 還原本地條目：不讓本地備份冒充已建檔，否則重按會被
            # 「今日已更新」擋下、永遠補不了同步（假成功死路）
            try:
                with open(INDUSTRY_DB_FILE, "r", encoding="utf-8") as f:
                    _local = json.load(f)
                if _old_entry is None:
                    _local.pop(sid, None)
                else:
                    _local[sid] = _old_entry
                with open(INDUSTRY_DB_FILE, "w", encoding="utf-8") as f:
                    json.dump(_local, f, ensure_ascii=False, indent=4)
            except Exception:
                pass
            invalidate_session_cached(st.session_state, _CLOUD_STATE_CACHE_KEY)
            return False, (f"⚠️ {company_name} 已生成，但雲端寫入未確認成功，"
                           "尚未建檔完成，請稍後再試（會重新生成）")
        st.session_state['INDUSTRY_DB'] = db
        return True, f"✅ {company_name} 更新並自動同步至雲端成功"
    
    # 若被濾網攔截，回傳具體的錯誤原因，絕不破壞既有資料庫
    error_msg = brief_text if brief_text else "AI 百科生成不完整，已取消寫入資料庫"
    return False, error_msg

# --- K線獲取與修正清洗防線 ---
# 手動 TTL 快取（修 P1-17）：成功依時段 300/3600 秒（修 P0-3），
# 空 K 線（抓取失敗）只短快取 60 秒，不被長 TTL 凍結。
# st.cache_data 無法依結果動態 TTL，故改 perf_cache.TTLCache。
_DF_CACHE = TTLCache()


def get_stock_df(sid):
    pure_sid = str(sid).split("(")[0].split(" ")[0].split(".")[0].strip()
    df = _DF_CACHE.get_or_fetch(
        pure_sid, lambda: _fetch_stock_df(sid),
        success_ttl=cache_ttl_seconds(), failure_ttl=60,
        is_success=lambda d: d is not None and not d.empty,
    )
    return df.copy()

def _fetch_stock_df(sid):
    # 🌟 加上 .split('.')[0]，確保傳入 3481.TW 或 6187.TWO 時自動還原為純數字 3481 與 6187
    sid = str(sid).split("(")[0].split(" ")[0].split(".")[0].strip()
    default_df = pd.DataFrame()
    suffixes = suffix_candidates(sid)  # 修 P1-16：官方名單對照
        
    for suffix in suffixes:
        try:
            ticker = yf.Ticker(f"{sid}{suffix}")
            df = ticker.history(period="2y", auto_adjust=True) 
            
            if df is not None and not df.empty and len(df) > 20:
                df = df.copy()
                if isinstance(df.columns, pd.MultiIndex): 
                    df.columns = df.columns.get_level_values(0)
                
                df = df.dropna(subset=['Close'])
                df = df[(df['Volume'] > 0) & (df['Volume'].notna())]
                df['Volume'] = df['Volume'] / 1000.0

                # 今日 K 補齊（修 P0-4）：週末 / 盤前 / 假日 / 停牌不補假 K。
                # 是否補由 tw_time.decide_kline_action 決定；今日有無交易
                # 以當日 1 分 K 是否存在驗證，拿不到訊號就保守不補。
                try:
                    f_info = ticker.fast_info
                    if f_info:
                        def _fi(key):
                            try:
                                v = f_info[key]
                            except Exception:
                                v = None
                            return float(v) if v else None

                        latest_price = _fi('last_price') or 0.0
                        ohlcv = {
                            'Open': _fi('open') or latest_price,
                            'High': _fi('day_high') or latest_price,
                            'Low': _fi('day_low') or latest_price,
                            'Close': latest_price,
                            'Volume': (_fi('last_volume') or 0.0) / 1000.0 or 0.01,
                        }
                        last_k_date = df.index[-1].date()
                        now_t = now_tw()

                        traded_today = None
                        if last_k_date < now_t.date() and has_opened_today(now_t):
                            try:
                                intra = ticker.history(period="1d", interval="1m")
                                traded_today = intraday_has_today(
                                    intra.index if intra is not None else None,
                                    today=now_t.date(),
                                )
                            except Exception:
                                traded_today = False

                        action, _reason = decide_kline_action(
                            last_k_date, now=now_t, traded_today=traded_today
                        )
                        if latest_price > 0 and action == "append":
                            new_timestamp = pd.Timestamp(now_t.date()).tz_localize(df.index.tz)
                            apply_ohlcv_row(df, new_timestamp, ohlcv)
                            df = df.sort_index()
                        elif latest_price > 0 and action == "update":
                            apply_ohlcv_row(df, df.index[-1], ohlcv)
                        # action == "skip"：週末 / 盤前 / 假日 / 停牌，保持原 K 線
                except Exception as ex:
                    print(f"動態補齊與快閃修正失敗 {sid}: {ex}")
                    st.sidebar.warning(f"⚠️ {sid} 今日K補齊失敗，顯示未補齊資料")

                if df.empty or len(df) < 20:
                    continue

                # 📈 技術指標計算區 (MA, MACD, KD, RSI)
                df['MA5'] = df['Close'].rolling(5).mean()
                df['MA10'] = df['Close'].rolling(10).mean()
                df['MA20'] = df['Close'].rolling(20).mean()
                df['MA60'] = df['Close'].rolling(60).mean()
                df['MA240'] = df['Close'].rolling(240).mean()
                df['Vol_MA5'] = df['Volume'].rolling(5).mean()
                
                exp1 = df['Close'].ewm(span=12, adjust=False).mean()
                exp2 = df['Close'].ewm(span=26, adjust=False).mean()
                df['DIF'] = exp1 - exp2
                df['DEA'] = df['DIF'].ewm(span=9, adjust=False).mean()
                df['MACD_Hist'] = df['DIF'] - df['DEA']
                
                low_9 = df['Low'].rolling(9).min()
                high_9 = df['High'].rolling(9).max()
                denom_kd = (high_9 - low_9).replace(0, 1)
                rsv = 100 * ((df['Close'] - low_9) / denom_kd)
                df['K'] = rsv.ewm(com=2, adjust=False).mean()
                df['D'] = df['K'].ewm(com=2, adjust=False).mean()
                
                delta = df['Close'].diff()
                gain = (delta.where(delta > 0, 0)).rolling(14).mean()
                loss = (-delta.where(delta < 0, 0)).rolling(14).mean()
                denom_rsi = loss.replace(0, 0.00001)
                rs = gain / denom_rsi
                df['RSI'] = 100 - (100 / (1 + rs))
                
                return df
                
        except Exception as e:
            print(f"抓取 {sid}{suffix} K線失敗: {e}")
            continue
    st.sidebar.error(f"❌ 無法抓取資料: {sid}")        
    return default_df

# ==============================================================================
# 💥 【V41.0 極速優化：直接從 df 讀取最新與昨收】
# ==============================================================================
def get_yahoo_web_quote_from_df(sid, df):
    quote = {"current": 0.0, "prev_close": 0.0, "open": 0.0, "high": 0.0, "low": 0.0, "volume_txt": "0.0"}
    
    if df is not None and len(df) >= 2:
        df.index = pd.to_datetime(df.index)
        last_row = df.iloc[-1]
        today_date = last_row.name.date()
        
        quote["current"] = float(last_row['Close'])
        quote["open"] = float(last_row['Open'])
        quote["high"] = float(last_row['High'])
        quote["low"] = float(last_row['Low'])
        quote["volume_txt"] = str(round(last_row['Volume'], 1))

        historical_data = df[df.index.date < today_date]
        if not historical_data.empty:
            quote["prev_close"] = float(historical_data.iloc[-1]['Close'])
        else:
            quote["prev_close"] = float(df.iloc[-2]['Close'])
            
    return quote

# ==============================================================================
# 💥 【共用 ticker.info 抓取（修 P1-17）】
# analysis / margin / realtime 三路徑共用同一份 info，同一檔同一輪
# 只抓一次。成功快取 60 秒（realtime 掛單最多舊 60 秒，換取不觸發
# Yahoo 限流；原 realtime TTL 5 秒太短），失敗短快取 30 秒。
# ==============================================================================
_INFO_CACHE = TTLCache()


def _ticker_candidates(sid):
    sid = str(sid).split('(')[0].split(' ')[0].strip()
    if ".TW" in sid.upper() or ".TWO" in sid.upper():
        return [sid]
    suffixes = suffix_candidates(sid)  # 修 P1-16：官方名單對照
    return [f"{sid}{s}" for s in suffixes]


def _fetch_ticker_info(sid):
    first_symbol = None
    for symbol in _ticker_candidates(sid):
        if first_symbol is None:
            first_symbol = symbol
        try:
            info = yf.Ticker(symbol).info or {}
            if info:
                return symbol, info
        except Exception:
            continue
    return first_symbol, {}


def get_ticker_info(sid):
    """回傳 (symbol, info dict 副本)；info 空表示抓取失敗。"""
    pure_sid = str(sid).split('(')[0].split(' ')[0].strip().upper()
    symbol, info = _INFO_CACHE.get_or_fetch(
        pure_sid, lambda: _fetch_ticker_info(sid),
        success_ttl=60, failure_ttl=30,
        is_success=lambda r: bool(r[1]),
    )
    return symbol, dict(info)


# ==============================================================================
# 💥 【V42.1 黑科技：基本面數據自體運算引擎 (台積電 PE 與 OTC 財報全面修復)】
# ==============================================================================
_ANALYSIS_CACHE = TTLCache()


def get_analysis_data(sid):
    result = _ANALYSIS_CACHE.get_or_fetch(
        str(sid), lambda: _fetch_analysis_data(sid),
        success_ttl=600, failure_ttl=60,
        is_success=lambda v: v is not None,
    )
    return dict(result) if isinstance(result, dict) else result


def _fetch_analysis_data(sid):
    symbol, info = get_ticker_info(sid)
    for _once in [symbol]:
        try:
            ticker = yf.Ticker(symbol)
            
            # --- 1. 預設從 Yahoo info 捷徑獲取 ---
            eps_val = info.get("trailingEps")
            pe_val = info.get("trailingPE")
            roe_val = info.get("returnOnEquity")
            debt_eq = info.get("debtToEquity")
            rev_growth = info.get("revenueGrowth", 0)
            inst_hold = (info.get("heldPercentInstitutions", 0) or 0) * 100

            # --- 2. 💥 動態自體補齊防線 ---
            try:
                # 抓取即時股價作為計算基準
                price = info.get("currentPrice") or info.get("previousClose")
                if not price:
                    try: price = getattr(ticker.fast_info, 'last_price', None)
                    except: pass

                # 💡【修復 A】：有 EPS 但 Yahoo 忘記給 PE (如台積電) -> 直接用即時股價反算！
                if eps_val is not None and eps_val > 0 and (pe_val is None or pd.isna(pe_val)) and price:
                    pe_val = price / eps_val

                # 💡【修復 B】：連 EPS 或 ROE 都缺 (常見於 OTC 股) -> 調閱季報重算
                if eps_val is None or roe_val is None:
                    q_inc = ticker.quarterly_income_stmt
                    q_bal = ticker.quarterly_balance_sheet
                    
                    if q_inc is not None and not q_inc.empty and 'Net Income' in q_inc.index:
                        ttm_net = q_inc.loc['Net Income'].dropna().iloc[:4].sum()
                        
                        shares = info.get("sharesOutstanding")
                        if not shares:
                            try: shares = getattr(ticker.fast_info, 'shares', None)
                            except: pass
                        
                        if shares and shares > 0:
                            calc_eps = ttm_net / shares
                            if eps_val is None: eps_val = calc_eps
                            if (pe_val is None or pd.isna(pe_val)) and price and calc_eps > 0: 
                                pe_val = price / calc_eps
                                
                        if q_bal is not None and not q_bal.empty and 'Stockholders Equity' in q_bal.index:
                            eq_series = q_bal.loc['Stockholders Equity'].dropna()
                            if not eq_series.empty:
                                equity = eq_series.iloc[0]
                                if equity > 0:
                                    if roe_val is None: roe_val = ttm_net / equity
                                    if debt_eq is None and 'Total Debt' in q_bal.index:
                                        debt_series = q_bal.loc['Total Debt'].dropna()
                                        if not debt_series.empty:
                                            debt_eq = (debt_series.iloc[0] / equity) * 100
            except Exception:
                pass 

            # --- 3. 統一格式化回傳 ---
            if info or pd.notna(eps_val):
                return {
                    "EPS": round(eps_val, 2) if pd.notna(eps_val) else "N/A",
                    "營收成長率": rev_growth if pd.notna(rev_growth) else 0,
                    "負債比": round(debt_eq, 2) if pd.notna(debt_eq) else 0,
                    "ROE": f"{round(roe_val * 100, 2)}%" if pd.notna(roe_val) else "N/A",
                    "本益比": round(pe_val, 2) if pd.notna(pe_val) else "N/A",
                    "法人持股": round(inst_hold, 2) if pd.notna(inst_hold) else 0.0
                }
        except Exception:
            continue
    return None

# ==============================================================================
# 📈 跨年度毛利與金融特許解析引擎
# ==============================================================================
_MARGIN_CACHE = TTLCache()


def get_financial_margin_trend(sid):
    result = _MARGIN_CACHE.get_or_fetch(
        str(sid), lambda: _fetch_financial_margin_trend(sid),
        success_ttl=3600, failure_ttl=60,
        is_success=lambda v: bool(v and v.get("has_data")),
    )
    return dict(result)


def _fetch_financial_margin_trend(sid):
    sid = str(sid).split('(')[0].split(' ')[0].strip()
    candidate_tickers = _ticker_candidates(sid)

    pure_num = sid.split('.')[0]
    is_finance_sector = pure_num.startswith("28") or pure_num.startswith("58")

    result = {
        "has_data": False,
        "latest_gm": "N/A",
        "latest_opm": "N/A",
        "annual_gm_dict": {},
        "quarterly_gm_dict": {},
        "gm_3y_diff": 0.0,
        "annual_rev_cagr": 0.0,
        "is_long_term_growth": False,
        "is_q_dip_opportunity": False,
        "status_tag": "⚖️ 財報中性",
        "diagnosis_text": "【資料不足，無法確認】"
    }

    if is_finance_sector:
        result["has_data"] = True
        result["latest_gm"] = "不適用(金融業)"
        result["is_long_term_growth"] = True
        result["status_tag"] = "🏛️ 金融特許・獲利穩健"
        result["diagnosis_text"] = "金融金控股無營業毛利項目，系統以整體獲利能力與籌碼鎖碼深度為主要評判防線。"
        return result

    for tk_symbol in candidate_tickers:
        try:
            ticker = yf.Ticker(tk_symbol)
            _symbol, info = get_ticker_info(sid)
            if info.get("grossMargins"):
                result["latest_gm"] = round(float(info["grossMargins"]) * 100, 2)
            if info.get("operatingMargins"):
                result["latest_opm"] = round(float(info["operatingMargins"]) * 100, 2)

            ann_stmt = ticker.income_stmt
            if ann_stmt is not None and not ann_stmt.empty:
                if "Gross Profit" in ann_stmt.index and "Total Revenue" in ann_stmt.index:
                    ann_cols = sorted(ann_stmt.columns)
                    ann_gms = {}
                    ann_revs = {}
                    for col in ann_cols:
                        yr_str = str(col.year)
                        gp = ann_stmt.loc["Gross Profit", col]
                        rev = ann_stmt.loc["Total Revenue", col]
                        if pd.notna(gp) and pd.notna(rev) and float(rev) > 0:
                            ann_gms[yr_str] = round((float(gp) / float(rev)) * 100, 2)
                            ann_revs[yr_str] = float(rev)
                    if len(ann_gms) >= 2:
                        result["has_data"] = True
                        result["annual_gm_dict"] = ann_gms
                        yrs = list(ann_gms.keys())
                        first_gm, last_gm = ann_gms[yrs[0]], ann_gms[yrs[-1]]
                        prev_gm = ann_gms[yrs[-2]]
                        result["gm_3y_diff"] = round(last_gm - first_gm, 2)
                        first_rev, last_rev = ann_revs[yrs[0]], ann_revs[yrs[-1]]
                        if first_rev > 0:
                            result["annual_rev_cagr"] = round(((last_rev - first_rev) / first_rev) * 100, 2)
                        if (last_gm >= first_gm or last_gm >= prev_gm) and result["annual_rev_cagr"] > 0:
                            result["is_long_term_growth"] = True

            q_stmt = ticker.quarterly_income_stmt
            q_rev_yoy = info.get("revenueGrowth", 0) or 0
            if q_stmt is not None and not q_stmt.empty:
                if "Gross Profit" in q_stmt.index and "Total Revenue" in q_stmt.index:
                    q_cols = sorted(q_stmt.columns)[-4:]
                    q_gms = {}
                    for col in q_cols:
                        q_label = f"{col.year}-Q{(col.month-1)//3 + 1}"
                        gp = q_stmt.loc["Gross Profit", col]
                        rev = q_stmt.loc["Total Revenue", col]
                        if pd.notna(gp) and pd.notna(rev) and float(rev) > 0:
                            q_gms[q_label] = round((float(gp) / float(rev)) * 100, 2)
                    result["quarterly_gm_dict"] = q_gms

            if result["has_data"]:
                q_vals = list(result["quarterly_gm_dict"].values())
                is_recent_q_dip = (q_rev_yoy < 0) or (len(q_vals) >= 2 and q_vals[-1] < q_vals[-2])
                if result["is_long_term_growth"] and not is_recent_q_dip:
                    result["status_tag"] = "🚀 長線毛利與營收雙成長"
                    result["diagnosis_text"] = f"歷年毛利率變動 {result['gm_3y_diff']:+.2f}%，多年度營收成長 {result['annual_rev_cagr']:+.1f}%。長線與單季基本面同步擴張！"
                elif result["is_long_term_growth"] and is_recent_q_dip:
                    result["is_q_dip_opportunity"] = True
                    result["status_tag"] = "💎 長線成長・單季逆風黃金坑"
                    result["diagnosis_text"] = f"雖近期單季小幅回檔，但跨年度毛利率成長 {result['gm_3y_diff']:+.2f}%、年度營收趨勢正成長 ({result['annual_rev_cagr']:+.1f}%)，具備長線保護傘！"
                else:
                    result["status_tag"] = "⚠️ 長線毛利或營收趨緩"
                    result["diagnosis_text"] = f"跨年度毛利率變動 {result['gm_3y_diff']:+.2f}%，年度營收變動 {result['annual_rev_cagr']:+.1f}%。宜嚴守技術與籌碼防線。"
                break
        except Exception:
            continue
    return result

# 掛單專用：共用 get_ticker_info 快取（60 秒，修 P1-17），
# 不再每 5 秒打一次 Yahoo info。
def get_realtime_order(sid):
    _symbol, info = get_ticker_info(sid)
    if info:
        bid_price = info.get('bid') or 0  # 無掛單不以現價冒充委買
        ask_price = info.get('ask') or 0
        bid_size = info.get('bidSize') or 0
        ask_size = info.get('askSize') or 0
        return bid_price, ask_price, bid_size, ask_size
    return 0, 0, 0, 0

# --- Discord Webhook --- 共用 signal_log：檢查回傳、429 有限重試（修 P1-15）
def send_discord_webhook(webhook_url, embed_data):
    return _send_discord(webhook_url, embed_data)

# ==============================================================================
# 💥 全方位評分引擎 (兼容量能爆發、量縮惜售、深水潛龍、底背離與 ⭐多指標共振)
# ==============================================================================



# --- 雷達單次掃描 (已內建 ⭐ 多指標共振金星自動捕捉) ---
def run_single_scan_signal(sid, sname, webhook_url):
  df_scan = get_stock_df(sid)
  if df_scan.empty or len(df_scan) < 20:
    return None

  last, prev = df_scan.iloc[-1], df_scan.iloc[-2]
  clean_prices = get_yahoo_web_quote_from_df(sid, df_scan)
  current_price = clean_prices["current"]
  prev_price = clean_prices["prev_close"]

  price_change = round(current_price - prev_price, 2)
  change_pct = (
      round((price_change / prev_price) * 100, 2) if prev_price > 0 else 0.0
  )
  change_sign = "▲" if price_change > 0 else ("▼" if price_change < 0 else " ")
  color_hex = 15158332 if price_change >= 0 else 3066993

  today_volume = last["Volume"]
  vol_ma5 = last["Vol_MA5"]
  vol_ratio = today_volume / vol_ma5 if vol_ma5 > 0 else 1

  a_data = get_analysis_data(sid)
  inst_val = (
      a_data["法人持股"]
      if (a_data and "法人持股" in a_data and a_data["法人持股"] != "N/A")
      else 0
  )
  chip_info = f"法人持股 {round(inst_val, 1)}% " + (
      "(大戶鎖碼)" if inst_val > 25 else "(散戶主導)"
  )

  flow = volume_flow(df_scan)  # 修 P1-2：正規化量能流向比
  chip_flow_status = flow["status"]

  weighted_support, _ = calculate_structural_support(df_scan)
  support_text = (
      f"🟢 關鍵支撐守住 ({weighted_support} 元)"
      if current_price >= weighted_support
      else f"🔴 關鍵支撐失守 ({weighted_support} 元)"
  )
  ma_status = (
      "🔥 強勢多頭 (5 > 10 > 20MA)"
      if last["MA5"] > last["MA10"] > last["MA20"]
      else "💤 區間整理"
  )

  # === 訊號判定（共用 signals.py，修 P0-6/P1-3/P1-4）===
  # 優先序：出貨陷阱 > 金星 > 潛龍 > 突破 > 惜售 > 背離
  # 陷阱為獨立警示，金星只能附加註記、不能取消陷阱；
  # 強勢突破另加價格條件（收盤 > 20MA 且 > 昨收）。
  # 修 P1-5：網頁版接大盤天氣判定，與背景掃描一致；
  # DANGER 或資料取得失敗（UNKNOWN）時暫停突破判定（fail-closed）。
  try:
      _mkt_status, _, _ = get_market_weather()
  except Exception:
      _mkt_status = "UNKNOWN"
  _allow_breakout = _mkt_status in ("SAFE", "WARNING")
  has_star, star_msg = check_bull_resonance_signal(df_scan)
  chip_dumping = flow["is_outflow"]

  decision = decide_signal(
      vol_ratio=vol_ratio,
      chip_dumping=chip_dumping,
      allow_breakout=_allow_breakout,
      current_price=current_price,
      prev_close=prev_price,
      ma20=last.get("MA20"),
      ma5=last.get("MA5"),
      rsi=last["RSI"],
      inst_val=inst_val,
      has_star=has_star,
      star_msg=star_msg,
      dragon_support=detect_dragon_support(
          df_scan, current_price, today_volume, last["RSI"],
          chip_dumping, inst_val,
      ),
      divergence=detect_divergence(
          df_scan, current_price, last["RSI"], chip_dumping),
  )
  status_msg = decision["status_msg"]
  signals_triggered = decision["triggered"]
  is_trap = decision["is_trap"]
  if decision["color_hex"] is not None:
    color_hex = decision["color_hex"]

  if signals_triggered:
    fin_trend = get_financial_margin_trend(sid)
    score = calculate_composite_score(
        flow["ratio"],
        vol_ratio,
        is_long_term_growth=fin_trend["is_long_term_growth"],
        is_q_dip=fin_trend["is_q_dip_opportunity"],
        signal_type=decision["primary"]["msg"],  # 評分只看主訊號，陷阱不拿金星共振加分
    )

    ann_gm_str = (
        " ➔ ".join(
            [f"{k[-2:]}年:{v}%" for k, v in fin_trend["annual_gm_dict"].items()]
        )
        if fin_trend["annual_gm_dict"]
        else f"最新: {fin_trend['latest_gm']}"
    )
    q_gm_str = (
        " ➔ ".join(
            [f"{k[-2:]}:{v}%" for k, v in fin_trend["quarterly_gm_dict"].items()]
        )
        if fin_trend["quarterly_gm_dict"]
        else "暫無季序列"
    )

    alert_description = (
        f"🔥 **綜合火力評分：{score} 分**\n\n"
        f"🔗 [點擊前往 Yahoo 股市查看"
        f" {sname}](https://tw.stock.yahoo.com/quote/{sid})\n\n"
        f"**表面型態**：**`{status_msg}`**"
        + (f"｜{granville_annotation(df_scan)}" if granville_annotation(df_scan) else "")
    )

    now_time = now_tw().strftime("%m/%d %H:%M")

    embed = {
        "title": (
            f"{'💀 出貨陷阱警示' if is_trap else ('⭐ 金星共振警報' if has_star else '🚨 黑馬雷達警戒')}：{sname}"
            f" ({sid})"
        ),
        "description": alert_description,
        "color": color_hex,
        "fields": [
            {
                "name": "💰 實時報價",
                "value": (
                    f"現價：**`{round(current_price, 2)}`**"
                    f" 元\n漲跌：**`{change_sign} {abs(price_change)}`**"
                    f" ({change_pct}%)"
                ),
                "inline": True,
            },
            {
                "name": "📊 技術與成交量能",
                "value": (
                    f"RSI 指標：`{round(last['RSI'], 1)}`\n成交量比：`{round(vol_ratio, 2)}x`"
                    f" (`{round(today_volume, 1)}`張/`{round(vol_ma5, 1)}`張)"
                ),
                "inline": True,
            },
            {
                "name": "🛡️ 關鍵結構支撐位",
                "value": f"`{support_text}`",
                "inline": False,
            },
            {
                "name": "📈 趨勢與量能流向",
                "value": (
                    f"技術趨勢：`{ma_status}`\n量能流向：{chip_flow_status}"
                ),
                "inline": False,
            },
            {
                "name": "👥 法人持股（Yahoo）",
                "value": f"`{chip_info}`",
                "inline": False,
            },
            {
                "name": "📈 歷年毛利軌跡",
                "value": (
                    f"判定：**`{fin_trend['status_tag']}`**\n年度：`{ann_gm_str}`\n近季：`{q_gm_str}`\n解析：{fin_trend['diagnosis_text']}"
                ),
                "inline": False,
            },
        ],
        "footer": {"text": f"秉諺的黑馬自動監控引擎 • 偵測時間: {now_time}"},
    }
    return {
        "sid": sid,
        "sname": sname,
        "score": score,
        "current_price": current_price,
        "status_msg": status_msg,
        "has_star": has_star,
        "is_trap": is_trap,
        "primary_key": decision["primary"]["key"] if decision["primary"] else None,
        "secondary_keys": [s["key"] for s in decision["secondary"]],
        "embed": embed,
    }
  return None

# --- 全域預設選中代號 ---
current_stocks_dict = st.session_state['STOCK_DICT'] if 'STOCK_DICT' in st.session_state else load_stock_dict()
if 'selected_sid' not in st.session_state:
    st.session_state['selected_sid'] = list(current_stocks_dict.keys())[0] if current_stocks_dict else "2330"

# ==============================================================================
# 📊 獨立擴充模組：策略多週期持股勝率模擬分析儀 (V43.0 靜默清洗與實戰勝率優化版)
# ==============================================================================
def _render_walk_forward(samples_by_period):
    """Walk-forward 驗證區塊：樣本依時間切段看勝率穩定性＋顯著性。

    samples_by_period: {"T+5": [{"date","signal","return_pct"}, ...], ...}
    只用即時樣本；無樣本時顯示累積中說明，不報錯。
    """
    st.markdown("### 🧪 Walk-forward 驗證（勝率可不可信）")
    st.caption(
        "白話看：把樣本依時間切成幾段，逐段看勝率穩不穩（某一段特別高、"
        "其他段普通＝可能只是那段行情運氣好）；95% 信賴區間是勝率的合理範圍；"
        "p 值 < 0.05 才算顯著高於 50%（排除丟銅板運氣）。"
        "每訊號少於 30 筆標「樣本不足」，數字僅供參考、結論不可靠。"
        "出貨陷阱之後跌才算判對，平均報酬亦以判對方向計（陷阱跌為正）；整體含陷阱判對、"
        "不受上方訊號篩選影響（只套日期區間），與下方績效體檢「整體買訊」"
        "不含陷阱的口徑不同，樣本數對不起來是正常的。"
    )
    periods = [p for p, rows in samples_by_period.items() if rows]
    if not periods:
        st.info("📭 尚無即時回測樣本，Walk-forward 驗證累積中；"
                "樣本累積到每訊號 30 筆以上後，這裡會顯示分段勝率與顯著性。")
        return
    default_idx = periods.index("T+5") if "T+5" in periods else 0
    period = st.selectbox("選擇驗證持有期", periods, index=default_idx,
                          key="wf_period")
    result = walk_forward_validation(samples_by_period[period])

    def _pct(x):
        return "—" if x is None else f"{x * 100:.1f}%"

    def _row(name, s):
        folds = " / ".join(_pct(f["win_rate"]) for f in s["folds"]) or "—"
        verdict = {"樣本不足": "⚠️ 樣本不足", "顯著高於 50%": "✅ 顯著高於 50%",
                   "未顯著": "➖ 未顯著"}[s["verdict"]]
        return {
            "訊號": name,
            "樣本數": s["n"],
            "勝率": _pct(s["win_rate"]),
            "平均報酬": ("—" if s["avg_return"] is None
                         else f"{s['avg_return']:+.2f}%".replace("-0.00%", "+0.00%")),
            "勝率 95% 信賴區間": f"{_pct(s['ci_low'])} ~ {_pct(s['ci_high'])}",
            "p 值（>50%）": ("—" if s["p_value"] is None
                             else ("<0.001" if s["p_value"] < 0.001
                                   else f"{s['p_value']:.3f}")),
            "分段勝率（時間序）": folds,
            "穩定性（段間標準差）": ("—" if s["stability_std"] is None
                                     else f"{s['stability_std'] * 100:.1f}pp"),
            "判定": verdict,
        }

    table = [_row("整體（含陷阱判對）", result["overall"])]
    table += [_row(sig, s) for sig, s in result["by_signal"].items()]
    st.dataframe(pd.DataFrame(table), use_container_width=True, hide_index=True)

def _render_performance_check(samples_by_period):
    """輕量績效體檢：逐筆訊號統計（借 QuantStats 指標概念，不裝套件）。

    只讀即時回測樣本顯示，不動評分/掃描/推播/回測定義。
    """
    st.markdown("### 🩺 績效體檢（逐筆訊號統計）")
    st.caption(
        "白話看：勝率要配賺賠比一起看——期望值（每筆平均報酬）為正、"
        "Profit Factor（總獲利÷總虧損）大於 1，才算贏的比輸的多；"
        "Payoff 是平均獲利÷平均虧損。少於 30 筆標「樣本不足」，數字僅供參考。"
        "這是逐筆訊號統計，不是投資組合淨值：持有期重疊、未定義資金配置，"
        "所以不顯示 Sharpe／CAGR／最大回撤（硬算會失真）。"
        "出貨陷阱分開列、以判對方向計（之後跌＝正值），不混入整體買訊；"
        "不受上方訊號篩選影響（只套日期區間）。標準差為樣本標準差。"
    )
    if not any(samples_by_period.values()):
        st.info("📭 尚無即時回測樣本，績效體檢累積中。")
        return
    periods = ["T+1", "T+3", "T+5", "T+10", "T+20"]
    if samples_by_period.get("T+5"):
        default_idx = 2
    else:
        default_idx = next((i for i, p in enumerate(periods)
                            if samples_by_period.get(p)), 2)
    _cur = st.session_state.get("perf_period")
    if _cur in periods and not samples_by_period.get(_cur):
        st.session_state["perf_period"] = periods[default_idx]
    period = st.selectbox("選擇體檢持有期", periods, index=default_idx,
                          key="perf_period")
    if not samples_by_period.get(period):
        st.info(f"📭 {period} 尚無滿期即時樣本，換其他持有期或等樣本到期。")
        return
    result = performance_check(samples_by_period[period])

    def _pct(x):
        return "—" if x is None else f"{x * 100:.1f}%"

    def _ret(x):
        if x is None:
            return "—"
        return f"{x + 0.0:+.2f}%".replace("-0.00%", "+0.00%")

    def _ratio(x):
        if x is None:
            return "—"
        return "∞（無虧損）" if x == float("inf") else f"{x:.2f}"

    def _row(name, s):
        return {
            "訊號": name,
            "樣本數": s["n"],
            "勝率": _pct(s["win_rate"]),
            "平均報酬（期望值/筆）": _ret(s["expectancy"]),
            "平均獲利": _ret(s["avg_win"]),
            "平均虧損": _ret(s["avg_loss"]),
            "Payoff": _ratio(s["payoff_ratio"]),
            "Profit Factor": _ratio(s["profit_factor"]),
            "最佳": _ret(s["best"]),
            "最差": _ret(s["worst"]),
            "中位數": _ret(s["median"]),
            "標準差": ("—" if s["stdev"] is None else f"{s['stdev']:.2f}%"),
            "判定": "✅ 樣本足夠" if s["sufficient"] else "⚠️ 樣本不足",
        }

    table = [_row("整體買訊（不含陷阱）", result["overall"])]
    table += [_row(sig, s) for sig, s in result["by_signal"].items()
              if "出貨陷阱" not in sig]
    if result["trap"] is not None:
        table.append(_row("💀【出貨陷阱】（判對方向）", result["trap"]))
    st.dataframe(pd.DataFrame(table), use_container_width=True, hide_index=True)


def render_backtest_dashboard():
    def force_clean(x):
        s = str(x)
        if "多指標共振" in s or "金星" in s: return "⭐【多指標共振】"
        if "強勢突破" in s: return "🚨【強勢突破】"
        if "大戶惜售" in s: return "💎【大戶惜售】"
        if "出貨陷阱" in s: return "💀【出貨陷阱】"
        if "深水區潛龍" in s: return "🐉【深水區潛龍】"
        if "底背離" in s or "背離" in s: return "🔥【低檔底背離】"
        return "⚖️ 區間溫和"

    # 預先建立全市場「純股號 -> 純中文名稱」映射表，確保連續鎖碼清單皆有正確公司名稱
    import re
    code_to_name = {}
    for fn_name in ("load_full_market", "load_stock_dict"):
        if fn_name in globals() and callable(globals()[fn_name]):
            try:
                d_obj = globals()[fn_name]()
                if isinstance(d_obj, dict):
                    for k, v in d_obj.items():
                        k_str = str(k).strip()
                        v_str = str(v.get("name") or v.get("名稱") or "") if isinstance(v, dict) else str(v).strip()
                        m_c = re.match(r'^([0-9]{4,6}[A-Za-z]?)', k_str) or re.search(r'([0-9]{4,6}[A-Za-z]?)', v_str)
                        if m_c:
                            c_code = m_c.group(1)
                            for t_cand in (v_str, k_str):
                                cln = re.sub(r'(?i)' + re.escape(c_code) + r'(\.TWO|\.TW)?', '', t_cand)
                                cln = re.sub(r'(?i)\.TWO|\.TW', '', cln).replace('(', '').replace(')', '').replace('（', '').replace('）', '').strip()
                                if cln and cln != c_code:
                                    code_to_name[c_code] = cln
                                    break
            except Exception:
                pass

    _hist_rows = 0
    try:
        with open(SIGNAL_HISTORY_PATH, encoding="utf-8-sig") as _f:
            _hist_rows = max(sum(1 for _ in _f) - 1, 0)
    except Exception:
        pass
    with st.expander(f"連續鎖碼偵測｜歷史訊號 {_hist_rows} 筆", expanded=False):
        st.markdown("### 🏹 連續鎖碼偵測中心")
    
        col_main, col_info = st.columns([2.5, 1])
    
        with col_info:
            st.markdown("""
            <div style="background: linear-gradient(145deg, #141516, #0f1011); 
                        border: 1px solid #23252a; 
                        border-left: 5px solid #828fff; 
                        padding: 18px 20px; 
                        border-radius: 12px; 
                        box-shadow: 0 6px 16px rgba(0, 0, 0, 0.35);">
                <div style="display: flex; align-items: center; gap: 10px; margin-bottom: 14px; border-bottom: 1px solid #23252a; padding-bottom: 10px;">
                    <span style="font-size: 22px;">🏹</span>
                    <span style="color: #828fff; font-size: 18px; font-weight: 900; letter-spacing: 0.5px;">連續鎖碼偵測核心指南</span>
                </div>
                <div style="color: #f7f8f8; font-size: 15px; line-height: 1.7; display: flex; flex-direction: column; gap: 10px;">
                    <div>
                        🔍 <strong style="color: #67e8f9;">運作原理：</strong>
                        調閱歷史資料庫，過濾出最近 N 個交易日<strong>連續出現相同核心訊號</strong>的極端強勢股。
                    </div>
                    <div>
                        🛡️ <strong style="color: #a7f3d0;">策略意義：</strong>
                        徹底消滅「單日一日遊」的假突破與騙線，確認主力大戶正在<strong>分批持續吸籌或強勢鎖碼</strong>。
                    </div>
                    <div>
                        ⏰ <strong style="color: #fed7aa;">實戰時機：</strong>
                        建議於<strong>每日開盤前（08:30）</strong>檢視最新名單，直接將其列為當日早盤核心重兵盯盤對象。
                    </div>
                </div>
                <div style="margin-top: 14px; padding: 8px 12px; background: rgba(250, 204, 21, 0.08); border: 1px solid rgba(250, 204, 21, 0.25); border-radius: 8px; color: #facc15; font-size: 13.5px; font-weight: 600; display: flex; align-items: center; gap: 6px;">
                    <span>📌</span>
                    <span>單日多次掃描將自動以最後一次狀態為準</span>
                </div>
            </div>
            """, unsafe_allow_html=True)

        with col_main:
            log_file_path = SIGNAL_HISTORY_PATH
            if os.path.exists(log_file_path):
                try:
                    df_history = pd.read_csv(log_file_path, encoding="utf-8-sig", on_bad_lines='skip')
                    df_history.columns = [c.strip() for c in df_history.columns]
                    if "日期時間" in df_history.columns and "股票代號" in df_history.columns and "核心訊號" in df_history.columns:
                        df_history['日期'] = pd.to_datetime(df_history['日期時間'], errors='coerce').dt.date
                        df_history = df_history.dropna(subset=['日期'])
                    
                        # 靜默清洗 1：統一剝離 .TW/.TWO 後綴，確保同股跨日能正確歸戶
                        df_history['股票代號'] = df_history['股票代號'].astype(str).str.split('.').str[0].str.strip()
                        df_history['核心訊號'] = df_history['核心訊號'].apply(force_clean)
                    
                        # 靜默清洗 2：排除非多頭鎖碼訊號（剔除區間溫和與出貨陷阱）
                        df_history = df_history[~df_history['核心訊號'].isin(["⚖️ 區間溫和", "💀【出貨陷阱】"])]
                    
                        df_daily = df_history.drop_duplicates(subset=['日期', '股票代號'], keep='last')
                        all_available_dates = sorted(df_daily['日期'].unique(), reverse=True)
                    
                        tab1, tab2 = st.tabs(["🚀 最新盤前偵測", "⏪ 歷史時光機回測"])
                        with tab1:
                            target_days = st.slider("🔥 選擇最近連續上榜天數", min_value=2, max_value=5, value=2, key="slider_latest")
                            consecutive_stocks = []
                            date_range_info = ""
                            if len(all_available_dates) >= target_days:
                                check_dates = all_available_dates[:target_days]
                                start_date_str = min(check_dates).strftime("%m/%d")
                                end_date_str = max(check_dates).strftime("%m/%d")
                                date_range_info = f"(觸發區間: {start_date_str} ~ {end_date_str})"
                                df_recent = df_daily[df_daily['日期'].isin(check_dates)]
                                for ticker, group in df_recent.groupby('股票代號'):
                                    if len(group) == target_days and group['核心訊號'].nunique() == 1:
                                        signal_name = group['核心訊號'].iloc[0]
                                        raw_s_name = str(group['股票名稱'].iloc[0]).strip() if '股票名稱' in group.columns else ""
                                        stock_name = raw_s_name if (raw_s_name and raw_s_name != "nan" and raw_s_name != ticker) else code_to_name.get(ticker, "")
                                        consecutive_stocks.append(f"{ticker} {stock_name} - {signal_name}")
                            st.markdown(f"**查看最近 {target_days} 日連續上榜清單 {date_range_info}**")
                            if True:
                                if consecutive_stocks:
                                    for item in consecutive_stocks:
                                        st.success(f"✅ {item}")
                                else:
                                    st.info("該區間內，暫無連續出現相同訊號的標的。")

                        with tab2:
                            col_d1, col_d2 = st.columns(2)
                            with col_d1:
                                default_date = all_available_dates[0] if all_available_dates else today_tw()
                                base_date = st.date_input("📅 選擇歷史基準日", value=default_date)
                            with col_d2:
                                target_days_hist = st.slider("🔥 選擇歷史連續天數", min_value=2, max_value=5, value=2, key="slider_hist")
                            consecutive_stocks_hist = []
                            date_range_info_hist = ""
                            past_dates = [d for d in all_available_dates if d <= base_date]
                            if len(past_dates) >= target_days_hist:
                                check_dates_hist = past_dates[:target_days_hist]
                                start_date_str_h = min(check_dates_hist).strftime("%m/%d")
                                end_date_str_h = max(check_dates_hist).strftime("%m/%d")
                                date_range_info_hist = f"(觸發區間: {start_date_str_h} ~ {end_date_str_h})"
                                df_hist_range = df_daily[df_daily['日期'].isin(check_dates_hist)]
                                for ticker, group in df_hist_range.groupby('股票代號'):
                                    if len(group) == target_days_hist and group['核心訊號'].nunique() == 1:
                                        signal_name = group['核心訊號'].iloc[0]
                                        raw_s_name = str(group['股票名稱'].iloc[0]).strip() if '股票名稱' in group.columns else ""
                                        stock_name = raw_s_name if (raw_s_name and raw_s_name != "nan" and raw_s_name != ticker) else code_to_name.get(ticker, "")
                                        consecutive_stocks_hist.append(f"{ticker} {stock_name} - {signal_name}")
                            st.markdown(f"**查看歷史 {target_days_hist} 日連續上榜清單 {date_range_info_hist}**")
                            if True:
                                if consecutive_stocks_hist:
                                    for item in consecutive_stocks_hist:
                                        st.success(f"✅ {item}")
                                else:
                                    st.info(f"在 {date_range_info_hist} 區間內，無連續出現相同訊號的標的。")
                except Exception as e:
                    st.error(f"連續偵測運算發生錯誤: {e}")
            else:
                st.warning("尚未產生回測日誌，無法進行連續偵測。")

    st.markdown("---")
    st.markdown("## 📈 策略多週期持股勝率模擬分析儀")
    
    file_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "signal_history_backtest.csv")
    if not os.path.exists(file_path):
        st.warning(f"尚未偵測到 {file_path}，請確認回測引擎是否已執行完畢。")
        return 
    
    try:
        df = pd.read_csv(file_path, encoding="utf-8-sig", on_bad_lines='skip')
        df.columns = [c.strip() for c in df.columns]
        raw_total_count = len(df)
        # 修 P0-7：回推金星（選股偏差）與即時樣本分開，須在訊號清洗前辨識
        if "核心訊號" in df.columns and "日期時間" in df.columns:
            df["樣本來源"] = classify_sample_source(df)
        else:
            df["樣本來源"] = SOURCE_LIVE

        signal_col = "核心訊號" if "核心訊號" in df.columns else ("訊號" if "訊號" in df.columns else None)
        if not signal_col:
            st.error(f"找不到『核心訊號』欄位。目前欄位: {df.columns.tolist()}")
            return

        # ======================================================================
        # ⚡ 背景靜默清洗引擎：直接刪除舊世代不符條件資料、異常值與連續重複追高雜訊
        # ======================================================================
        df[signal_col] = df[signal_col].apply(force_clean)
        df = df[df[signal_col] != "⚖️ 區間溫和"].copy()

        if "日期時間" in df.columns:
            df['日期時間'] = pd.to_datetime(df['日期時間'], errors='coerce')
            df = df.dropna(subset=['日期時間']).sort_values('日期時間', ascending=True)
            
            # 僅保留近期條件最穩定的近 45 天通報數據
            max_dt_all = df['日期時間'].max()
            stable_cutoff = max_dt_all - pd.Timedelta(days=45)
            df = df[df['日期時間'] >= stable_cutoff].copy()

        if "觸發價格" in df.columns:
            df["觸發價格"] = pd.to_numeric(df["觸發價格"], errors="coerce")
            df = df[df["觸發價格"] > 0].copy()

        if "股票代號" in df.columns and "日期時間" in df.columns:
            df["股票代號"] = df["股票代號"].astype(str).str.split(".").str[0].str.strip()
            kept_indices = []
            last_seen_map = {}
            for idx, row in df.iterrows():
                key_pair = (row["股票代號"], row[signal_col])
                cur_d = row["日期時間"].date()
                if key_pair not in last_seen_map or (cur_d - last_seen_map[key_pair]).days >= 5:
                    kept_indices.append(idx)
                    last_seen_map[key_pair] = cur_d
            df = df.loc[kept_indices].copy()

        if df.empty:
            if raw_total_count == 0:
                st.info("📭 V46 紀元重置後尚無回測樣本，訊號累積中；待回測引擎執行後將以新口徑產生報表。")
            else:
                st.warning("⚠️ 清理舊資料後，目前尚無符合條件的近期穩定回測數據。")
            _render_walk_forward({})
            _render_performance_check({})
            return

        min_date = df['日期時間'].dt.date.min()
        max_date = df['日期時間'].dt.date.max()

        # 📌 單行驗證狀態列：直接顯示 45 天過濾範圍與五大核心訊號各自的實際觸發筆數
        all_five_signals = ["⭐【多指標共振】","🚨【強勢突破】", "💎【大戶惜售】", "🔥【低檔底背離】", "🐉【深水區潛龍】", "💀【出貨陷阱】"]
        sig_counts = df[signal_col].value_counts().to_dict()
        sig_count_str = " ｜ ".join([f"{s}: `{sig_counts.get(s, 0)}筆`" for s in all_five_signals])
        st.caption(
            f"✅ **已自動啟用近 45 日純淨資料庫**（資料區間：`{min_date}` ~ `{max_date}`，由原始 `{raw_total_count}` 筆洗鍊出 **`{len(df)}` 筆**獨立訊號）  \n"
            f"📊 **五大訊號區間觸發統計**：{sig_count_str} *(註：0 筆代表近期盤勢未觸發該訊號條件)*"
        )

        col1, col2 = st.columns(2)
        with col1:
            default_start = max(min_date, max_date - datetime.timedelta(days=30))
            selected_dates = st.date_input("🗓️ 選擇回測區間", value=[default_start, max_date], min_value=min_date, max_value=max_date)

        with col2:
            available_signals = df[signal_col].dropna().unique().tolist()
            default_bullish = [s for s in available_signals if s != "💀【出貨陷阱】"] or available_signals
            selected_signals = st.multiselect("🎯 選擇欲分析的訊號型態", options=available_signals, default=default_bullish)

        # Walk-forward／績效體檢用「只套日期、不套訊號篩選」的樣本：
        # 訊號篩選預設排除出貨陷阱，若共用篩選後 df，陷阱列預設看不到。
        df_all_signals = df
        if len(selected_dates) == 2:
            start_date, end_date = selected_dates
            df_all_signals = df[(df['日期時間'].dt.date >= start_date) & (df['日期時間'].dt.date <= end_date)]
        elif len(selected_dates) == 1:
            start_date = selected_dates[0]
            df_all_signals = df[(df['日期時間'].dt.date == start_date)]
        df = df_all_signals[df_all_signals[signal_col].isin(selected_signals)]
        
        if df.empty:
            st.warning("⚠️ 在目前的篩選條件下，沒有找到任何符合的回測數據。")
            # 體檢/WF 不受訊號篩選影響：區間內只有陷阱時仍要看得到
            _live_all = df_all_signals[df_all_signals["樣本來源"] == SOURCE_LIVE] \
                if "樣本來源" in df_all_signals.columns else df_all_signals.iloc[0:0]
            _samples = {}
            for _col in [c for c in df_all_signals.columns if "報酬率(%)" in c]:
                _rets = pd.to_numeric(
                    _live_all[_col].astype(str).str.replace('%', ''), errors='coerce')
                _samples[_col.split(" ")[0]] = [
                    {"date": d, "signal": sg, "return_pct": r}
                    for d, sg, r in zip(_live_all['日期時間'],
                                        _live_all[signal_col], _rets)
                    if pd.notna(r)
                ]
            with st.expander("勝率圖表／Walk-forward／績效體檢", expanded=False):
                st.caption("🧾 只算即時樣本；口徑：T+1 開盤進場、T+N 第 N 交易日收盤，"
                           f"已扣交易成本 {BACKTEST_COST_PCT}%。")
                _render_walk_forward(_samples)
                _render_performance_check(_samples)
            return

        reward_cols = [c for c in df.columns if "報酬率(%)" in c]
        # 預設勝率只算即時樣本；回推樣本另列（選股偏差，修 P0-7）
        n_live = int((df["樣本來源"] == SOURCE_LIVE).sum())
        n_back = int((df["樣本來源"] == SOURCE_BACKFILLED).sum())
        st.caption(
            f"🧾 樣本來源：即時 {n_live} 筆（勝率以此計算）｜回推 {n_back} 筆"
            "（舊金星時光機以今日自選股回推，有選股偏差，僅供參考）  \n"
            f"💰 口徑：T+1 開盤進場（還原價）、T+N 為第 N 交易日收盤，"
            f"已扣交易成本 {BACKTEST_COST_PCT}%（手續費買賣各 0.1425% + 證交稅 0.3%，"
            "未含滑價，漲跌停無法成交未處理）"
            + ("" if "進場價格" in df.columns else
               "  \n⚠️ 目前報表仍為舊口徑計算，待回測引擎下次執行後才換新口徑。")
        )
        df_live = df[df["樣本來源"] == SOURCE_LIVE]
        df_plot = df_live[[signal_col] + reward_cols].copy()
        
        # 修 P0-5：不再把 0 報酬改 NaN、不再用「曾到過 5%」墊高後續報酬；
        # T+N 顯示真實持有報酬，0 報酬計入勝率分母。
        for col in reward_cols:
            df_plot[col] = pd.to_numeric(df_plot[col].astype(str).str.replace('%', ''), errors='coerce')

        periods = ["T+1", "T+3", "T+5", "T+10", "T+20"]
        ordered_cols = [f"{p} 報酬率(%)" for p in periods if f"{p} 報酬率(%)" in df_plot.columns]

        _t5 = df_plot["T+5 報酬率(%)"].dropna() if "T+5 報酬率(%)" in df_plot.columns else []
        _t5_wr = f"T+5 勝率 {(len(_t5[_t5 > 0]) / len(_t5) * 100):.1f}%（{len(_t5)} 筆）" if len(_t5) else "T+5 尚無滿期樣本"
        with st.expander(f"勝率圖表／Walk-forward／績效體檢｜即時 {n_live} 筆・{_t5_wr}", expanded=False):
            fig = go.Figure()
        
            signal_color_map = {
                "⭐【多指標共振】": "#fde047",
                "🚨【強勢突破】": "#c084fc",
                "💎【大戶惜售】": "#34d399",
                "💀【出貨陷阱】": "#f87171",
                "🐉【深水區潛龍】": "#fb923c",
                "🔥【低檔底背離】": "#facc15",
                "⚖️ 區間溫和": "#8a8f98"
            }

            grouped = df_plot.groupby(signal_col)
            dynamic_insights = []

            for signal_name, group_df in grouped:
                win_rates = []
                text_labels = []
                for p in periods:
                    col_name = f"{p} 報酬率(%)"
                    if col_name in group_df.columns:
                        valid_data = group_df[col_name].dropna()
                        # 🌟 關鍵修正：若該週期尚無任何滿期樣本 (len == 0)，填 None 不畫點，防止 T+20 假性摔到 0.0%
                        if len(valid_data) > 0:
                            if signal_name == "💀【出貨陷阱】":
                                wr = (len(valid_data[valid_data < 0]) / len(valid_data)) * 100
                            else:
                                wr = (len(valid_data[valid_data > 0]) / len(valid_data)) * 100
                            win_rates.append(wr)
                            text_labels.append(f"{wr:.1f}%")
                        else:
                            win_rates.append(None)
                            text_labels.append("")
                    else:
                        win_rates.append(None)
                        text_labels.append("")
            
                valid_wrs = [w for w in win_rates if w is not None]
                if valid_wrs and max(valid_wrs) > 0:
                    best_val = max(valid_wrs)
                    best_period = periods[win_rates.index(best_val)]
                    dynamic_insights.append(f"**{signal_name}** 在 **{best_period}** 勝率最高（`{best_val:.1f}%`）")

                line_color = signal_color_map.get(signal_name, "#828fff")
                fig.add_trace(go.Scatter(
                    x=periods, y=win_rates, mode='lines+markers+text',
                    name=signal_name, text=text_labels,
                    textposition="top center", line=dict(width=3, color=line_color),
                    marker=dict(size=10),
                    connectgaps=False
                ))
        
            fig.update_layout(
                title="不同訊號之多週期勝率演變交叉圖", 
                xaxis_title="持有週期", 
                yaxis_title="勝率 (%)",
                yaxis=dict(range=[0, 110]), 
                hovermode="x unified",
                legend=dict(orientation="h", yanchor="top", y=-0.2, xanchor="center", x=0.5),
                margin=dict(l=20, r=20, t=60, b=120)
            )
        
            st.plotly_chart(fig, use_container_width=True)

            # 每期樣本數與平均報酬（即時樣本；未到期不計入但樣本數可見，修 P1-12）
            summary_live = summarize_win_rates(df_plot, signal_col, reward_cols=ordered_cols)
            if not summary_live.empty:
                st.caption("📋 即時樣本每期樣本數／勝率／平均報酬（0 報酬計入分母）")
                st.dataframe(summary_live, use_container_width=True, hide_index=True)
            df_back = df[df["樣本來源"] == SOURCE_BACKFILLED]
            if not df_back.empty:
                back_plot = df_back[[signal_col] + reward_cols].copy()
                for col in reward_cols:
                    back_plot[col] = pd.to_numeric(back_plot[col].astype(str).str.replace('%', ''), errors='coerce')
                summary_back = summarize_win_rates(back_plot, signal_col, reward_cols=ordered_cols)
                if not summary_back.empty:
                    st.caption("⏪ 回推樣本（選股偏差，勿與即時混算）每期樣本數／勝率／平均報酬")
                    st.dataframe(summary_back, use_container_width=True, hide_index=True)

            # Walk-forward 驗證：只用即時樣本（回推有選股偏差，不混算）
            df_wf_live = df_all_signals[df_all_signals["樣本來源"] == SOURCE_LIVE]
            wf_samples = {}
            for col in ordered_cols:
                period_name = col.split(" ")[0]
                rets = pd.to_numeric(
                    df_wf_live[col].astype(str).str.replace('%', ''), errors='coerce')
                wf_samples[period_name] = [
                    {"date": d, "signal": s, "return_pct": r}
                    for d, s, r in zip(df_wf_live['日期時間'], df_wf_live[signal_col], rets)
                    if pd.notna(r)
                ]
            _render_walk_forward(wf_samples)
            _render_performance_check(wf_samples)

            if dynamic_insights:
                insight_summary = " ｜ ".join(dynamic_insights[:3])
                st.success(f"🎯 **即時週期勝率指引**：{insight_summary}")

            st.markdown("""
            <div style="background: linear-gradient(135deg, #141516, #0f1011); 
                        border: 1px solid #23252a; 
                        border-radius: 10px; 
                        padding: 14px 18px; 
                        margin-top: 15px;">
                <div style="color: #828fff; font-weight: 800; font-size: 15px; margin-bottom: 8px;">
                    📚 雷達五大核心訊號實戰導航（將滑鼠移至 <span style="color:#facc15; font-size: 17px; cursor: help;">❓</span> 查看操盤定義）：
                </div>
                <div style="display: flex; flex-wrap: wrap; gap: 15px; font-size: 14px; color: #d0d6e0;">
                    <div>
                        <strong>🚨【強勢突破】</strong>
                        <span style="cursor: help; color: #828fff; font-weight: bold; font-size: 16px;" 
                              title="【量比 >= 1.15 倍 且無量能強流出】&#10;量能爆發且流向偏多。&#10;💡 操作建議：適合短打追價，若 T+1~T+3 勝率見頂應即時分批停利。">❓</span>
                    </div>
                    <div>
                        <strong>💎【大戶惜售】</strong>
                        <span style="cursor: help; color: #828fff; font-weight: bold; font-size: 16px;" 
                              title="【量比 < 0.7 倍 極致量縮 + 站穩 5MA + RSI >= 50】&#10;極端洗盤結束，籌碼全數鎖定在莊家手中，散戶浮額出盡。&#10;💡 操作建議：真突破機率高達 90%，適合中長線持有 (T+5~T+10) 賺取完整波段。">❓</span>
                    </div>
                    <div>
                        <strong>🔥【低檔底背離】</strong>
                        <span style="cursor: help; color: #828fff; font-weight: bold; font-size: 16px;" 
                              title="【股價創 10 日新低，但 RSI 拒絕破低且落於 < 40 超跌區】&#10;空方力道衰竭，主力大戶趁破底恐慌默默低接吸籌。&#10;💡 操作建議：屬於左側超跌反轉點，密切注意 T+3~T+5 黃金獲利期！">❓</span>
                    </div>
                    <div>
                        <strong>🐉【深水區潛龍】</strong>
                        <span style="cursor: help; color: #828fff; font-weight: bold; font-size: 16px;" 
                              title="【回測 60MA 季線 / 240MA 年線 + 極致量縮 + RSI <= 35】&#10;回測長線支撐且無量能強流出，通常具備強大防禦彈力。&#10;💡 操作建議：安全低階位階，停損空間小、波段盈虧比極佳。">❓</span>
                    </div>
                    <div>
                        <strong>💀【出貨陷阱】</strong>
                        <span style="cursor: help; color: #828fff; font-weight: bold; font-size: 16px;" 
                              title="【成交量爆量 (>= 1.15倍)，但主力籌碼 5 日急劇大倒貨】&#10;高檔假拉抬真出貨，專誘多單追高的毒蘋果。&#10;💡 操作建議：嚴禁追高接刀！已有持股者應於紅棒逢高拔檔。">❓</span>
                    </div>
                </div>
            </div>
            """, unsafe_allow_html=True)

    except Exception as e:
        st.error(f"儀表板渲染失敗: {e}")

# ==============================================================================
# 🌪️ 系統擴充：大盤宏觀天氣預報 (避震器)
# ==============================================================================
_MARKET_CACHE = TTLCache()


def get_market_weather():
    return _MARKET_CACHE.get_or_fetch(
        "TWII", _fetch_market_weather,
        success_ttl=3600, failure_ttl=60,
        is_success=lambda v: v[0] != "UNKNOWN",
    )


def _fetch_market_weather():
    try:
        twii = yf.download("^TWII", period="2mo", progress=False)
        if twii.empty:
            return "UNKNOWN", 0, 0
            
        if isinstance(twii.columns, pd.MultiIndex):
            twii.columns = twii.columns.get_level_values(0)
            
        twii['20MA'] = twii['Close'].rolling(window=20).mean()
        
        latest_close = float(twii['Close'].iloc[-1])
        latest_20ma = float(twii['20MA'].iloc[-1])
        prev_close = float(twii['Close'].iloc[-2])
        
        daily_drop = ((latest_close - prev_close) / prev_close) * 100
        
        if daily_drop <= -2.5 or latest_close < latest_20ma:
            return "DANGER", daily_drop, latest_close
        elif latest_close > latest_20ma and daily_drop > 0:
            return "SAFE", daily_drop, latest_close
        else:
            return "WARNING", daily_drop, latest_close
    except Exception:
        return "UNKNOWN", 0, 0

# ==============================================================================
# 側邊欄與視角切換控制
# ==============================================================================
with st.sidebar:
    st.sidebar.markdown("""
        <div style="background: linear-gradient(135deg, #1e3a8a, #000000); padding: 20px; border-radius: 15px; border: 1.5px solid #5e6ad2; text-align: center; box-shadow: 0 4px 15px rgba(59, 130, 246, 0.3);">
            <h1 style="color: #828fff; font-size: 20px; font-weight: 900; margin: 0; letter-spacing: 2px;">🚀 戰情操控中心</h1>
            <p style="color: #8a8f98; font-size: 12px; margin-top:8px; font-weight: 500;">吳秉諺 專屬 AI 投資系統 __APP_VERSION__</p>
        </div>
        """.replace("__APP_VERSION__", APP_VERSION), unsafe_allow_html=True)

    st.sidebar.write("") 
    st.sidebar.markdown("### 🌐 系統視角切換")
    
    if 'app_mode' not in st.session_state:
        st.session_state['app_mode'] = "🎯 個股戰情室"
        
    col1, col2 = st.sidebar.columns(2)
    if col1.button("🎯 個股戰情", use_container_width=True, type="primary" if st.session_state['app_mode'] == "🎯 個股戰情室" else "secondary"):
        st.session_state['app_mode'] = "🎯 個股戰情室"
        st.rerun()
        
    if col2.button("📊 回測中心", use_container_width=True, type="primary" if st.session_state['app_mode'] == "📊 策略回測中心" else "secondary"):
        st.session_state['app_mode'] = "📊 策略回測中心"
        st.rerun()

    app_mode = st.session_state['app_mode']
    st.sidebar.divider()

    # 自動刷新開關：狀態存 session_state，頁面頂部依此決定是否掛計時器。
    st.sidebar.toggle(
        "自動刷新（盤中每 5 分鐘）",
        key="auto_refresh_enabled",
        help="開啟：盤中每 5 分鐘自動更新，盤後自動停止。"
             "關閉：完全不自動更新，看一半不會被打斷，要新資料請手動重新整理。",
    )
    if not st.session_state["auto_refresh_enabled"]:
        st.sidebar.caption("自動刷新：已關閉，不會自己更新。")
    elif is_market_open(now):
        st.sidebar.caption("自動刷新：開啟中，目前盤中，每 5 分鐘更新一次。")
    else:
        st.sidebar.caption("自動刷新：開啟中，目前盤後／休市，已停止更新；下個交易日開盤後請手動重新整理一次。")
    st.sidebar.divider()

    status, drop_pct, close_idx = get_market_weather()
    _macro_title = {
        "DANGER": f"大盤環境｜🔴 極端警戒 {close_idx:,.0f} 點 {drop_pct:.2f}%",
        "WARNING": f"大盤環境｜🟡 震盪整理 {close_idx:,.0f} 點 {drop_pct:.2f}%",
        "SAFE": f"大盤環境｜🟢 多頭 {close_idx:,.0f} 點 +{drop_pct:.2f}%",
    }.get(status, "大盤環境｜⚠️ 連線異常")
    # 平常摺疊省側欄空間讓自選清單往上；極端警戒自動展開不藏警告
    with st.sidebar.expander(_macro_title, expanded=(status == "DANGER")):
        if status == "DANGER":
            st.warning("🔴 **極端警戒 (破月線/重挫)**\n\n系統建議：流動性枯竭風險極高，暫停所有【量能爆發突破】追價策略，提高現金水位。")
        elif status == "WARNING":
            st.warning("🟡 **震盪整理 (測試支撐)**\n\n系統建議：大盤動能放緩，可縮小部位，優先關注【大戶惜售】之抗跌標的。")
        elif status == "SAFE":
            st.success("🟢 **多頭防護網開啟**\n\n系統建議：月線之上安全運行，雙核心策略可正常執行。")
        else:
            st.warning("⚠️ **大盤連線暫時異常**\n\nYahoo API 目前無回應。這不會影響您的個股雷達功能，系統將於稍後自動重試。")
        
    st.sidebar.divider()

# 💥 畫面分流魔法 (主程式攔截點)
if app_mode == "📊 策略回測中心":
    render_backtest_dashboard()
    st.stop()

# ==============================================================================
# 🎯 個股戰情室 (當切換至個股模式時，以下才會執行)
# ==============================================================================
with st.sidebar:
    # 1. 🎯 每日戰情室 (聚焦核心標的)
    current_stocks = load_stock_dict()
    _wl_count, _radar_count = count_watchlist_and_radar(current_stocks)
    _radar_note = f"｜雷達臨時 {_radar_count} 檔" if _radar_count else ""
    st.markdown(f"### 每日戰情室｜自選 {_wl_count} 檔{_radar_note}")
    options_list = list(current_stocks.keys())

    try:
        current_idx = options_list.index(st.session_state['selected_sid'])
    except Exception:
        current_idx = 0

    target_sid = st.selectbox(
        "選擇每日觀察標的",
        options=options_list,
        index=current_idx,
        format_func=lambda sid: current_stocks.get(sid, sid) if str(sid) in str(current_stocks.get(sid, '')) else f"{sid} ({current_stocks.get(sid, sid)})",
        key="target_sid_selectbox"
    )
    st.session_state['selected_sid'] = target_sid
    clean_target_sid = str(target_sid).strip()

    # 自選清單可掃視表格（純顯示）：價格/漲跌/訊號只用金星掃描已抓的
    # 快取結果，不在開頁時逐檔抓價拖慢或洗額度；未掃描時顯示「—」。
    with st.expander(f"自選清單｜共 {_wl_count} 檔{_radar_note}", expanded=False):
        _wl_query = st.text_input("搜尋自選股（代號或名稱）", key="watchlist_filter",
                                  placeholder="例：2330 或 台積電")
        _scan_rows = {r["sid"]: r for r in st.session_state.get("watchlist_scan_rows", [])}
        _wl_rows = []
        for _sid, _name in current_stocks.items():
            _pure = str(_name).replace(str(_sid), "").replace("(", "").replace(")", "").strip()
            if _wl_query and _wl_query.strip() not in f"{_sid} {_pure}":
                continue
            _r = _scan_rows.get(_sid, {})
            _chg = _r.get("change_pct", "—")
            _tag = _r.get("tag", "—")
            if _sid == clean_target_sid:
                _tag = f"{_tag}・目前檢視" if _tag != "—" else "目前檢視"
            _wl_rows.append({
                "代號／名稱": f"{_sid} {_pure}",
                "價格": _r.get("price", "—"),
                "日漲跌": f"{_chg:+.2f}%" if isinstance(_chg, (int, float)) else "—",
                "訊號": _tag,
            })
        st.caption(f"顯示 {len(_wl_rows)}／{len(current_stocks)} 檔（自選 {_wl_count}＋雷達臨時 {_radar_count}）"
                   + (f"（價格為 {st.session_state.get('watchlist_scan_at', '')} 掃描結果）"
                      if _scan_rows else "（按下方掃描後補價格與訊號）"))
        st.dataframe(pd.DataFrame(_wl_rows), use_container_width=True, hide_index=True, height=320)

    # 移除與一般操作分開，避免誤觸；刪除邏輯（tombstone 同步）不變
    with st.expander("管理自選股｜移除目前標的", expanded=False):
        st.caption(f"將 {clean_target_sid} 移出戰情室並同步雲端；此操作與日常切換分開放置。")
        if st.button("🗑️ 移除目前標的", key=f"del_{clean_target_sid}",
                     help=f"從每日戰情室移除 {clean_target_sid}，並同步更新雲端資料庫"):
            if len(current_stocks) <= 1:
                st.sidebar.error("⚠️ 戰情室至少需保留 1 檔標的，無法全數刪除！")
            else:
                current_stocks.pop(clean_target_sid, None)
                save_stock_dict(current_stocks, deleted_sids=[clean_target_sid])
                st.session_state['STOCK_DICT'] = current_stocks
                st.session_state['selected_sid'] = list(current_stocks.keys())[0]
                st.toast(f"🗑️ 已成功將 {clean_target_sid} 移出戰情室！", icon="✅")
                time.sleep(0.5)
                st.rerun()

    # 自選股金星快篩：同一趟抓取順手留價格/漲跌給上方表格，不另抓資料
    if st.button(
        "⭐ 掃描自選股：誰剛亮金星？",
        use_container_width=True,
        help="免逐檔點開 K 線！一鍵找出自選清單中『今日或昨日』剛跳出多指標共振金星的標的",
    ):
      star_hits = []
      scan_rows = []
      with st.spinner("⭐ 正在巡檢自選股 K 線金星共振訊號..."):
        for k_sid, k_name in current_stocks.items():
          df_k = get_stock_df(k_sid)
          is_star, star_tag = check_bull_resonance_signal(df_k)
          _price = _chg = "—"
          try:
            _price = round(float(df_k["Close"].iloc[-1]), 2)
            _prev = float(df_k["Close"].iloc[-2])
            _chg = round((_price - _prev) / _prev * 100, 2) if _prev else "—"
          except Exception:
            pass
          day_tag = ("今日金星" if "今日" in star_tag else "昨日金星") if is_star else "—"
          scan_rows.append({"sid": k_sid, "price": _price, "change_pct": _chg, "tag": day_tag})
          if is_star:
            star_hits.append({"sid": k_sid, "name": k_name, "price": _price, "tag": day_tag})
      st.session_state["recent_star_hits"] = star_hits
      st.session_state["watchlist_scan_rows"] = scan_rows
      st.session_state["watchlist_scan_at"] = now_tw().strftime("%m/%d %H:%M")
      st.rerun()  # 讓上方自選表格同輪更新價格/時間戳

    if "recent_star_hits" in st.session_state:
      hits = st.session_state["recent_star_hits"]
      st.markdown("**掃描結果**")
      if hits:
        st.success(f"發現 {len(hits)} 檔自選股剛亮起共振金星，點下方按鈕跳轉：")
        for h in hits:
          if st.button(
              f"⭐ {h['name']}｜{h['price']}元 ({h['tag']})",
              key=f"jump_star_{h['sid']}",
              use_container_width=True,
          ):
            st.session_state["selected_sid"] = h["sid"]
            st.rerun()
      else:
        st.info("掃描完成：近 2 日自選股暫無新觸發之金星共振。")
    st.divider()

    # 2. 🔍 探索新標的 (全市場擴建)
    with st.expander("搜尋全市場｜加入自選"):
        full_market = load_full_market()
        search_options = [f"{sid} ({name})" for sid, name in full_market.items()]
        new_stock_input = st.selectbox("請輸入代號或名稱搜尋", options=search_options)
        
        if st.button("➕ 加入每日戰情室", use_container_width=True):
            if new_stock_input:
                raw_key = new_stock_input.split(" ")[0].strip()
                stock_name = full_market.get(raw_key, "未知標的")
                clean_new_sid = raw_key.split(".")[0]
                formatted_name = f"{clean_new_sid} ({stock_name})"
                
                current_stocks = load_stock_dict()
                if clean_new_sid not in current_stocks:
                    current_stocks[clean_new_sid] = formatted_name
                    save_stock_dict(current_stocks, added_sids=[clean_new_sid])
                    
                    st.session_state['STOCK_DICT'] = current_stocks
                    st.session_state['selected_sid'] = clean_new_sid
                    
                    st.success(f"✅ 已成功加入: {formatted_name} \n(百科請視需求手動點擊生成)")
                    time.sleep(0.8)
                    st.rerun()
                else:
                    st.warning(f"⚠️ {clean_new_sid} 此標的已在自選清單中，請勿重複新增！")
                
    # 3. 📅 歷史數據追蹤
    view_days = st.slider("歷史天數", 30, 240, 90, help="K 線圖顯示的歷史交易日數（30–240）")
    st.divider()

# ==============================================================================
# 🏢 AI 產業百科（全區塊通用防禦排版引擎）
# ==============================================================================
db = load_industry_db()
target_sid_str = str(target_sid).strip()
stock_info = db.get(target_sid_str)
_enc_summary = f"已建檔・更新 {stock_info.get('last_updated', '未知')}" if stock_info else "未建檔"
st.sidebar.markdown("### AI 產業百科", help="這裡展示由 AI 深度生成的企業基本面...")
st.sidebar.caption(_enc_summary)
# 最近一次生成結果持久顯示（不被 rerun 吞掉，2026-12-26 4958 教訓）
_enc_result = encyclopedia_result_for(st.session_state, target_sid_str)
if _enc_result:
    _enc_when = f"（{_enc_result['when']}）" if _enc_result.get("when") else ""
    if _enc_result["success"]:
        st.sidebar.success(f"{_enc_result['message']}{_enc_when}")
    else:
        st.sidebar.error(f"上次生成失敗{_enc_when}：{_enc_result['message']}")

if stock_info:
    def universal_format(data):
        """全區塊通用解析器：支援遞迴解析多維度物件"""
        if not data or data == "【資料不足，無法確認】":
            return "暫無資料"
        
        lines = []
        if isinstance(data, list):
            for item in data:
                if isinstance(item, dict):
                    name = item.get("name") or item.get("company") or item.get("title") or "相關項目"
                    desc = item.get("description") or item.get("desc") or item.get("detail") or ""
                    lines.append(f"- **{name}**：{desc}" if desc else f"- **{name}**")
                elif isinstance(item, list):
                    lines.append(universal_format(item))
                else:
                    lines.append(f"- {str(item).strip()}")
            return "\n\n".join(lines)
            
        elif isinstance(data, dict):
            for k, v in data.items():
                label = str(k).strip()
                if isinstance(v, list):
                    sub_content = "\n".join([f"  • {x}" for x in v])
                    lines.append(f"**🔸 {label}**：\n{sub_content}")
                elif isinstance(v, dict):
                    lines.append(f"**🔸 {label}**：\n{universal_format(v)}")
                else:
                    lines.append(f"**🔸 {label}**：{str(v).strip()}")
            return "\n\n".join(lines)
            
        return str(data).strip()

    # 五大百科區塊全面採用 universal_format
    with st.sidebar.expander("🎯 個股主要業務", expanded=False):
        st.info(universal_format(stock_info.get("company_brief")))
        
    with st.sidebar.expander("📍 產業市場規模", expanded=False):
        st.info(universal_format(stock_info.get("overview")))
        
    with st.sidebar.expander("🔗 產業價值鏈", expanded=False):
        st.info(universal_format(stock_info.get("value_chain")))
        
    with st.sidebar.expander("🔗 相關競爭對手", expanded=False):
        st.markdown(universal_format(stock_info.get("competitors")))
        
    with st.sidebar.expander("📈 產業驅動因子", expanded=False):
        st.info(universal_format(stock_info.get("drivers")))
            
    # ✅ 修復 1：退出 expander，與 expander 同層級對齊
    last_updated_str = stock_info.get('last_updated', '2020-01-01')
    try:
        last_updated_date = datetime.date.fromisoformat(last_updated_str)
        days_old = (today_tw() - last_updated_date).days
        if days_old >= 20:
            st.sidebar.warning(f"⚠️ 百科已 {days_old} 天未更新（建議 20 天更新一次），可點擊下方按鈕更新")
        else:
            st.sidebar.caption(f"✨ 百科更新時間：{last_updated_str}（{days_old} 天前，20 天內不建議重跑 AI）")
    except Exception:
        st.sidebar.caption(f"✨ 百科更新時間：{last_updated_str}")
        
    s_url = stock_info.get("source_url") or f"https://www.google.com/search?q=台股+{stock_info.get('name', target_sid_str)}+產業分析"
    html_btn = (
        '<div style="text-align: right; margin-bottom: 10px;">'
        f'<a href="{s_url}" target="_blank" style="color: #828fff; text-decoration: none; font-size: 13px; font-weight: 600;">'
        '🔍 查看 AI 參考來源網頁 →</a></div>'
    )
    st.sidebar.markdown(html_btn, unsafe_allow_html=True)

    _force_enc = st.sidebar.checkbox("強制更新百科（20 天內仍要重跑 AI）", key=f"force_enc_{target_sid_str}")
    if st.sidebar.button("🔄 更新這檔百科", key=f"re_up_{target_sid_str}", use_container_width=True):
        _allowed, _days, _gmsg = encyclopedia_guard(stock_info, today_tw().isoformat(), force=_force_enc)
        if not _allowed:
            st.sidebar.warning(f"🛡️ {_gmsg}")
            st.stop()
        with st.sidebar.status(f"🚀 正在重塑 {target_sid_str} 產業百科...", expanded=True) as status:
            prog_bar = st.progress(0, text="準備發動 AI 引擎...")
            try:
                success, msg = auto_update_industry_db(
                    target_sid_str,
                    on_stage=lambda t, pct=50: prog_bar.progress(pct, text=t))
            except Exception as _enc_e:
                success, msg = False, format_ai_error("百科生成", _enc_e)
            record_encyclopedia_result(st.session_state, target_sid_str, success, msg, now_tw().strftime("%m-%d %H:%M:%S"))
            if success:
                prog_bar.progress(100, text="✅ 百科更新成功！")
                status.update(label="✅ 百科更新成功！", state="complete", expanded=False)
                st.rerun()
            else:
                prog_bar.error("⚠️ 更新過程發生中斷")
                st.write(f"系統回報: {msg}")
                status.update(label="❌ 更新失敗", state="error")
                
else:
    # ✅ 確保 else 區塊精確縮排
    st.sidebar.warning(f"⚠️ 庫存中無 {target_sid_str} 的資料")
    if st.sidebar.button("🎯 消耗額度生成百科", key=f"init_{target_sid_str}", use_container_width=True):
        with st.sidebar.status(f"🤖 正在為 {target_sid_str} 建立全新百科...", expanded=True) as status:
            prog_bar = st.progress(0, text="準備發動 AI 引擎...")
            try:
                success, msg = auto_update_industry_db(
                    target_sid_str,
                    on_stage=lambda t, pct=50: prog_bar.progress(pct, text=t))
            except Exception as _enc_e:
                success, msg = False, format_ai_error("百科生成", _enc_e)
            record_encyclopedia_result(st.session_state, target_sid_str, success, msg, now_tw().strftime("%m-%d %H:%M:%S"))
            if success:
                prog_bar.progress(100, text="✅ 全新百科建立完成！")
                status.update(label="🎉 百科建檔成功！", state="complete", expanded=False)
                st.rerun()
            else:
                prog_bar.error("⚠️ 生成過程發生中斷")
                st.write(f"系統回報: {msg}")
                status.update(label="❌ 生成失敗", state="error")

# ✅ 修復 2：完全退出 if/else 區塊（回到最外層），確保系統工具永遠可見且不會引發 IndentationError
# 6. 🩺 系統檢修區
st.sidebar.divider()
with st.sidebar.expander("系統後勤工具", expanded=False):
    st.markdown("**AI 連線測試**")
    if st.button("🔍 版本測試", use_container_width=True):
        st.toast("正在測試...")
    if st.button("📋 模型清單", use_container_width=True):
        try:
            models = [m.name.replace("models/", "") for m in call_ai_with_timeout(lambda t: list(genai.list_models()), per_attempt_timeout=30, total_timeout=30) if 'generateContent' in m.supported_generation_methods]
            st.write("✅ 您的 API 金鑰確定開通支援的模型清單：")
            st.json(models)
        except Exception as ex:
            st.error(f"查詢失敗: {ex}")
            
    st.divider()
    st.markdown("**系統記憶體管理**")
    if st.button("🧹 強制清除系統快取", use_container_width=True):
        st.cache_data.clear()
        for _cache in (_DF_CACHE, _INFO_CACHE, _ANALYSIS_CACHE,
                       _MARGIN_CACHE, _MARKET_CACHE):
            _cache.invalidate()
        invalidate_session_cached(st.session_state, _CLOUD_STATE_CACHE_KEY)
        st.success("✅ 系統快取已完美清除！")
        time.sleep(1)
        st.rerun()
        
    st.divider()
    st.markdown("**資料庫管理 (已開啟全自動雲端同步)**")
    st.markdown("<span style='font-size: 13px; color: #00F0FF;'>☁️ 雲端雙向智慧合併</span>", unsafe_allow_html=True)
    if st.button("🚀 執行本地與雲端智慧合併", use_container_width=True, help="將本地 JSON 與 Google Sheets 取聯集智慧合併，絕不誤刪新資料！"):
        migrate_local_to_cloud()
    
    st.markdown("<span style='font-size: 13px; color: #8a8f98;'>💾 離線備份下載 (供更新 Gem 與 GitHub)</span>", unsafe_allow_html=True)
    latest_db_json = json.dumps(st.session_state.get('INDUSTRY_DB', {}), ensure_ascii=False, indent=4)
    st.download_button(
        "📥 下載最新百科 (industry_db.json)",
        latest_db_json,
        "industry_db.json",
        "application/json",
        use_container_width=True
    )
    
    clean_wl_dict = {
        k: str(v).replace(str(k), "").replace("(", "").replace(")", "").strip()
        for k, v in st.session_state.get('STOCK_DICT', {}).items()
        if "(⚡雷達)" not in str(v)
    }
    latest_wl_json = json.dumps(clean_wl_dict, ensure_ascii=False, indent=4)
    st.download_button(
        "📥 下載最新自選股 (watchlist.json)",
        latest_wl_json,
        "watchlist.json",
        "application/json",
        use_container_width=True
    )

    st.markdown("**策略回測分析**")
    if os.path.exists(SIGNAL_HISTORY_PATH):
        with open(SIGNAL_HISTORY_PATH, "rb") as f:
            st.download_button("📥 下載策略回測日誌", f.read(), "signal_history.csv", "text/csv", use_container_width=True)
        
        st.markdown("<span style='font-size: 13px; color: #8a8f98;'>🔄 **維護與還原 (覆蓋現有日誌)**</span>", unsafe_allow_html=True)
        uploaded_csv = st.file_uploader("上傳 CSV", type=["csv"], label_visibility="collapsed")
        if uploaded_csv is not None:
            try:
                with open(SIGNAL_HISTORY_PATH, "wb") as f:
                    f.write(uploaded_csv.getbuffer())
                st.success("✅ 乾淨的回測日誌已成功覆蓋上傳！")
            except Exception as e:
                st.error(f"上傳失敗: {e}")
    else:
        st.info("💡 雲端尚未生成回測紀錄。")                       

# ==============================================================================
# --- 數據加載線 ---
# ==============================================================================
match = re.search(r'\d+', str(target_sid))
clean_sid = match.group() if match else str(target_sid)

df = get_stock_df(clean_sid)
a_data = get_analysis_data(clean_sid)
bid_p, ask_p, bid_s, ask_s = get_realtime_order(clean_sid)

# ==============================================================================
# 💥 【V41.0 物理對齊：極致對稱的排版層級結構】
# ==============================================================================
if df is not None and not df.empty:
    last, prev = df.iloc[-1], df.iloc[-2]
    clean_prices = get_yahoo_web_quote_from_df(clean_sid, df)
    current_price = clean_prices["current"]
    prev_price = clean_prices["prev_close"]
    
    diff = round(current_price - prev_price, 2)
    diff_pct = round((diff / prev_price) * 100, 2) if prev_price > 0 else 0
    price_color = "#ef4444" if diff > 0 else ("#10b981" if diff < 0 else "white")
    arrow = "▲" if diff > 0 else ("▼" if diff < 0 else "-")
    
    today_open = float(last['Open'])
    today_high = float(last['High'])
    today_low = float(last['Low'])
    today_volume = last['Volume']
    vol_ma5 = last['Vol_MA5']
    
    vol_ratio = (today_volume / vol_ma5) if vol_ma5 > 0 else 1
    vol_ratio_pct = round(vol_ratio * 100, 1)

    # 1. 莊家防守成本線計算
    try:
        temp_df = df.tail(60).copy()
        top_3_vol_days = temp_df.nlargest(3, 'Volume')
        calculated_support = round(top_3_vol_days['Low'].mean(), 1)
        if 0.75 * current_price <= calculated_support <= 1.02 * current_price:
            weighted_support = calculated_support
        else:
            recent_low = round(df.tail(10)['Low'].min(), 1)
            if 0.75 * current_price <= recent_low <= 1.02 * current_price:
                weighted_support = recent_low
            else:
                weighted_support = round(current_price * 0.95, 1)
    except Exception:
        weighted_support = round(current_price * 0.95, 1)

    # 2. 量能動態標籤判定
    if vol_ratio > 1.5:
        vol_diag_msg = "⚡ 量能爆發"
        vol_diag_card_info = ("⚡ 【量能爆發】", "多空強烈表態，留意高階突破動能！", "success")
    elif vol_ratio < 0.7:
        is_above_ma5 = current_price >= last['MA5']
        is_strong_rsi = last['RSI'] >= 50
        inst_percent = a_data['法人持股'] if (a_data and a_data['法人持股'] != 'N/A') else 0
        if is_above_ma5 and (is_strong_rsi or inst_percent > 15):
            vol_diag_msg = "💎 大戶惜售 / 籌碼鎖定"
            vol_diag_card_info = (
                "💤 【量能明顯萎縮】",
                "💎 診斷：【大戶惜售 / 籌碼鎖定】\n\n• 現狀分析：量能大幅萎縮，但價格頑強守在 MA5 防線之上，顯示籌碼已被莊家大戶鎖死，散戶賣壓基本出盡。\n• 戰術提示：此處的突破有 90% 以上為「洗盤後的真突破」。建議沿著 MA5 / MA10 移動停利，偏多看待。",
                "warning"
            )
        else:
            vol_diag_msg = "🥶 人氣退潮"
            vol_diag_card_info = (
                "💤 【量能明顯萎縮】",
                "🥶 診斷：【人氣退潮 / 無人關注】\n\n• 現狀分析：量能萎縮且股價無力，跌破短期重要均線，市場炒作熱度退潮。\n• 戰術提示：此處拉高極大概率為「主力出貨的假突破」。建議嚴守紀律，切勿在此冒險接刀抄底。",
                "error"
            )
    else:
        vol_diag_msg = "⚖️ 量能溫和"
        vol_diag_card_info = ("⚖️ 【量能溫和】", "正常健康換手，股價沿著原有技術阻力平穩震盪中。", "info")

    # 3. 股票名稱與 RSI 狀態
    plot_df = df.tail(view_days)
    rsi_val = round(plot_df['RSI'].dropna().iloc[-1], 2) if not plot_df['RSI'].dropna().empty else 50.0
    inst_val = a_data.get('法人持股', 0) if a_data else 0
    chip_advice = " (大戶鎖碼中)" if inst_val > 25 else " (散戶主導中)"
    
    if rsi_val > 80: color, msg = "#ef4444", f"⚠️【高檔過熱：禁止追高{chip_advice}】"
    elif rsi_val < 40: color, msg = "#10b981", f"✅【低檔安全：留意佈局{chip_advice}】"
    else: color, msg = "#f59e0b", f"⚖️【區間震盪：觀望趨勢{chip_advice}】"

    current_dict = load_stock_dict()
    if clean_sid in current_dict:
        sname = current_dict[clean_sid]
        display_name = sname if clean_sid in sname else f"{clean_sid} {sname}"
    else:
        display_name = str(target_sid)

    # ==============================================================================
    # 🌟 【第 1 層：頂部全寬戰情大看板】
    # ==============================================================================
    st.markdown(f"""<div style="background: linear-gradient(90deg, #111827, #000000); border-left: 10px solid {color}; padding: 18px 25px; border-radius: 12px; display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 15px; margin-bottom: 15px; border-top: 1px solid #141516; border-right: 1px solid #141516; border-bottom: 1px solid #141516;">
<div style="min-width: 0; flex:1 1 260px; display: flex; flex-direction: column; justify-content: space-between;">
<div style="display: flex; align-items: baseline; gap: 15px; margin-bottom: 5px;">
<h2 style="color:white; font-size: 32px; font-weight: 900; margin:0; letter-spacing: 1px;">{display_name}</h2>
<span style="font-size: 18px; color: {color}; font-weight: bold; background-color: rgba(255,255,255,0.05); padding: 2px 10px; border-radius: 20px;">RSI: {rsi_val:.1f}</span>
</div>
<p style="color:{color}; font-size: 20px; font-weight: bold; margin: 5px 0 0 0;">
{msg} <span style="color: #34343a; margin: 0 10px;">|</span> 
<span style="color: #f7f8f8; font-size: 16px; background-color: #141516; padding: 4px 12px; border-radius: 6px; border: 1px solid #34343a; display: inline-block; vertical-align: middle;">{vol_diag_msg}</span>
</p>
</div>
<div style="display: flex; align-items: center; gap: 20px; flex-wrap: wrap; justify-content: flex-end;">
<div style="text-align: right; padding-right: 20px; border-right: 2px solid #23252a;">
<p style="color: #8a8f98; font-size: 12px; margin: 0 0 4px 0; font-weight: bold;">最新報價</p>
<div style="display: flex; align-items: baseline; gap: 10px; justify-content: flex-end;">
<span style="color: {price_color}; font-size: 38px; font-weight: 900; line-height: 1;">{round(current_price, 2)}</span>
<span style="color: {price_color}; font-size: 18px; font-weight: bold;">{arrow} {abs(diff)} ({diff_pct}%)</span>
</div>
</div>
<div style="display: flex; gap: 8px;">
 <div style="background-color: #141516; width: 75px; padding: 8px 5px; border-radius: 8px; border: 1px solid #8a8f98; text-align: center;">
 <p style="color: #d0d6e0; font-size: 11px; margin: 0;">昨收</p>
 <p style="color: #f7f8f8; font-size: 17px; font-weight: bold; margin: 4px 0 0 0;">{round(prev_price, 2)}</p>
 </div>
 <div style="background-color: #141516; width: 75px; padding: 8px 5px; border-radius: 8px; border: 1px solid #828fff; text-align: center;">
 <p style="color: #828fff; font-size: 11px; margin: 0;">開盤</p>
 <p style="color: white; font-size: 17px; font-weight: bold; margin: 4px 0 0 0;">{round(today_open, 2)}</p>
 </div>
 <div style="background-color: #141516; width: 75px; padding: 8px 5px; border-radius: 8px; border: 1px solid #ef4444; text-align: center;">
 <p style="color: #ef4444; font-size: 11px; margin: 0;">最高</p>
 <p style="color: white; font-size: 17px; font-weight: bold; margin: 4px 0 0 0;">{round(today_high, 2)}</p>
 </div>
 <div style="background-color: #141516; width: 75px; padding: 8px 5px; border-radius: 8px; border: 1px solid #10b981; text-align: center;">
 <p style="color: #10b981; font-size: 11px; margin: 0;">最低</p>
 <p style="color: white; font-size: 17px; font-weight: bold; margin: 4px 0 0 0;">{round(today_low, 2)}</p>
 </div>
</div>
</div>
</div>""", unsafe_allow_html=True)

    # 價格橫幅下精簡摘要列（純顯示標籤，不進評分/訊號）
    _tone_colors = {"up": "#f87171", "down": "#4ade80", "warn": "#fbbf24", "flat": "#d0d6e0"}
    _tag_chips = "".join(
        f'<span style="display:inline-block; margin:2px 6px 2px 0; padding:4px 11px; '
        f'border-radius:999px; border:1px solid {_tone_colors[_t["tone"]]}; '
        f'color:{_tone_colors[_t["tone"]]}; font-size:13.5px; font-weight:700;">'
        f'{_t["label"]}：{_t["value"]}</span>'
        for _t in signal_tags(current_price, last['MA5'], last['MA10'], last['MA20'],
                              last['DIF'], last['DEA'], last['K'], last['D'],
                              rsi_val, vol_ratio, calculate_structural_support(df)[0]))  # 與圖表/右卡同一支撐價
    st.markdown(f'<div style="margin:2px 0 12px 0;">{_tag_chips}</div>', unsafe_allow_html=True)

    # ==============================================================================
    # 🌟 【第 2 層：核心交易雙屏對齊】
    # ==============================================================================
    pattern_hits = []  # 型態偵測（純顯示輔助），先初始化避免無資料分支 NameError
    consolidation_hits = []  # 整理型態候選（試做純顯示），同上先初始化
    col_chart, col_telemetry = st.columns([2.4, 1.6])
    
    with col_chart:
        bb_std = plot_df['Close'].rolling(20).std()
        bb_upper = plot_df['MA20'] + (bb_std * 2)
        bb_lower = plot_df['MA20'] - (bb_std * 2)

        macd_gold_cond = (plot_df['DIF'] > plot_df['DEA']) & (plot_df['DIF'].shift(1) <= plot_df['DEA'].shift(1))
        macd_dead_cond = (plot_df['DIF'] < plot_df['DEA']) & (plot_df['DIF'].shift(1) >= plot_df['DEA'].shift(1))
        kd_gold_cond = (plot_df['K'] > plot_df['D']) & (plot_df['K'].shift(1) <= plot_df['D'].shift(1))
        kd_dead_cond = (plot_df['K'] < plot_df['D']) & (plot_df['K'].shift(1) >= plot_df['D'].shift(1))
        vol_burst_cond = (plot_df['Close'] > plot_df['Open']) & (plot_df['Volume'] >= plot_df['Vol_MA5'] * 1.15)

        # 金星星星落點為確認日，零未來函數（修 P1-9）：與 live/回測共用 signals.golden_star_series
        bull_resonance_cond = golden_star_series(plot_df)
        bear_resonance_cond = kd_dead_cond & (macd_dead_cond | macd_dead_cond.shift(1, fill_value=False))

        resonance_hover_texts = []
        for idx_dt in plot_df.index:
            tags = []
            if bull_resonance_cond.loc[idx_dt]: tags.append("🌟【多頭強烈共振】")
            elif bear_resonance_cond.loc[idx_dt]: tags.append("⚠️【雙死叉共振轉弱】")
            if vol_burst_cond.loc[idx_dt]: tags.append("🔥爆量攻擊")
            if macd_gold_cond.loc[idx_dt]: tags.append("🌊MACD活叉")
            elif macd_dead_cond.loc[idx_dt]: tags.append("❄️MACD死叉")
            if kd_gold_cond.loc[idx_dt]: tags.append("⚡KD活叉")
            elif kd_dead_cond.loc[idx_dt]: tags.append("❄️KD死叉")
            if plot_df.loc[idx_dt, 'RSI'] < 40: tags.append("💎RSI低檔區")
            elif plot_df.loc[idx_dt, 'RSI'] > 80: tags.append("🚨RSI過熱區")
            resonance_hover_texts.append(" + ".join(tags) if tags else "⚖️ 指標平穩運行")

        # ✅ 在建立圖表 (make_subplots) 之前，先算出最新的關鍵結構支撐位！
        weighted_support, support_logic_str = calculate_structural_support(df)
        fig = make_subplots(
            rows=5, cols=1, shared_xaxes=True, vertical_spacing=0.045,
            row_heights=[0.42, 0.145, 0.145, 0.145, 0.145],
            subplot_titles=(
                    f"📈 {display_name} K線、均線與關鍵結構支撐 ({weighted_support}元) [⭐ 金色虛線 = 多指標共振買點]",
                "📊 成交量與 5日均量動能 (紅漲綠跌・橘金爆量突破)",
                "🌊 MACD 波段趨勢動能 (▲ 活叉買點 / ▼ 死叉賣點 ➔ 滑鼠移上自動顯示)",
                "⚡ KD 隨機轉折指標 (▲ 活叉 / ▼ 死叉・80超買 / 20超賣)",
                "🎯 RSI (14) 相對強弱與背離監控 (80過熱警戒 / 40低檔超跌)"
            )
        )

        # 第 1 層：K線 + 均線 + 布林通道 + 莊家防線
        fig.add_trace(go.Candlestick(
            x=plot_df.index, open=plot_df['Open'], high=plot_df['High'],
            low=plot_df['Low'], close=plot_df['Close'], name="K線",
            decreasing=dict(fillcolor='#00e676', line=dict(color='#00e676')),
            increasing=dict(fillcolor='#ff3b5c', line=dict(color='#ff3b5c')),
            text=resonance_hover_texts
        ), row=1, col=1)
        fig.add_trace(go.Scatter(x=plot_df.index, y=plot_df['MA5'], name="5MA", line=dict(color='#fb923c', width=1.5), hovertemplate="5MA: %{y:.2f}<extra></extra>"), row=1, col=1)
        fig.add_trace(go.Scatter(x=plot_df.index, y=plot_df['MA10'], name="10MA", line=dict(color='#828fff', width=1.5), hovertemplate="10MA: %{y:.2f}<extra></extra>"), row=1, col=1)
        fig.add_trace(go.Scatter(x=plot_df.index, y=plot_df['MA20'], name="20MA(月)", line=dict(color='#c084fc', width=1.8), hovertemplate="20MA: %{y:.2f}<extra></extra>"), row=1, col=1)
        fig.add_trace(go.Scatter(x=plot_df.index, y=plot_df['MA60'], name="60MA(季)", line=dict(color='#2dd4bf', width=2.2), hovertemplate="60MA: %{y:.2f}<extra></extra>"), row=1, col=1)
        fig.add_trace(go.Scatter(x=plot_df.index, y=plot_df['MA240'], name="240MA(年)", line=dict(color='#f7f8f8', width=2, dash='dot'), hovertemplate="240MA: %{y:.2f}<extra></extra>"), row=1, col=1)
        
        fig.add_trace(go.Scatter(x=plot_df.index, y=bb_upper, name="布林上軌", showlegend=False, line=dict(color='rgba(148, 163, 184, 0.4)', width=1, dash='dash'), hovertemplate="布林上軌: %{y:.2f}<extra></extra>"), row=1, col=1)
        fig.add_trace(go.Scatter(x=plot_df.index, y=bb_lower, name="布林下軌", showlegend=False, line=dict(color='rgba(148, 163, 184, 0.4)', width=1, dash='dash'), fill='tonexty', fillcolor='rgba(148, 163, 184, 0.04)', hovertemplate="布林下軌: %{y:.2f}<extra></extra>"), row=1, col=1)

        bull_res_df = plot_df[bull_resonance_cond]
        if not bull_res_df.empty:
            fig.add_trace(go.Scatter(
                x=bull_res_df.index, y=bull_res_df['Low'] * 0.985, mode='markers', name="⭐多指標共振",
                marker=dict(symbol='star', size=13, color='#facc15', line=dict(color='#000000', width=1)),
                hovertemplate="<b>🌟【多指標黃金共振買點】</b><br>KD + MACD/量能同步轉強！<extra></extra>"
            ), row=1, col=1)
            for res_dt in bull_res_df.index:
                fig.add_vline(x=res_dt, line_width=1.2, line_dash="dot", line_color="rgba(250, 204, 21, 0.35)")

        

        # 2. 優化關鍵支撐水平線：線條調細並半透明化，標籤移至左側並加上深色半透明底框防重疊
        fig.add_hline(
            y=weighted_support,
            line_dash="dash",
            line_color="rgba(245, 158, 11, 0.65)", # 👈 降低不透明度至 65%，不搶 K 線風采
            line_width=1.5,                        # 👈 線條改為 1.5px 更精緻
            annotation_text=f" 🛡️ 支撐 {weighted_support} ",
            annotation_position="bottom left",     # 左下避開右側最新 K 棒與型態標籤
            annotation_font=dict(color="#FDE68A", size=12),
            annotation_bgcolor="rgba(15, 23, 42, 0.85)", # 👈 加上深色半透明底框，壓在K線上也清晰可讀
            annotation_bordercolor="#F59E0B",
            annotation_borderwidth=1,
            row=1, col=1
        )

        # 型態反轉偵測（W底/M頂＋圓弧底/頂，純顯示輔助、非買賣訊號）：畫頸線與等距目標價
        pattern_hits = detect_double_patterns(df) + detect_rounded_patterns(df)
        # 整理型態候選（箱形/上升・下降三角形，試做純顯示）：不加分、不推播、不改排序
        consolidation_hits = detect_consolidation_patterns(df)
        pattern_hits.sort(key=lambda r: 0 if r["status"] == "CONFIRMED" else 1)
        _pattern_labels = {"W_BOTTOM": "W底", "M_TOP": "M頂",
                           "ROUNDED_BOTTOM": "圓弧底", "ROUNDED_TOP": "圓弧頂"}
        for _dp_i, dp in enumerate(pattern_hits):
            dp_is_w = dp["type"] in ("W_BOTTOM", "ROUNDED_BOTTOM")
            dp_label = _pattern_labels.get(dp["type"], "型態")
            dp_color = "#00E676" if dp_is_w else "#EF4444"
            fig.add_hline(
                y=dp["neckline"], line_dash="dash", line_color="#828fff", line_width=1.6,
                annotation_text=f" 📐 {dp_label}頸線 {dp['neckline']} ",
                annotation_position="bottom right" if dp_is_w else "top right", annotation_xshift=-_dp_i * 110,
                annotation_font=dict(color="#CFFAFE", size=12),
                annotation_bgcolor="rgba(8, 51, 68, 0.88)",
                annotation_bordercolor="#828fff", annotation_borderwidth=1,
                row=1, col=1,
            )
            fig.add_hline(
                y=dp["target"], line_dash="dot", line_color=dp_color, line_width=1.6,
                annotation_text=f" {'🎯' if dp_is_w else '⚠️'} {dp_label}{'目標' if dp_is_w else '測幅'} {dp['target']} ",
                annotation_position="top right" if dp_is_w else "bottom right", annotation_xshift=-_dp_i * 110,
                annotation_font=dict(color="#FFFFFF", size=12),
                annotation_bgcolor="rgba(15, 23, 42, 0.88)",
                annotation_bordercolor=dp_color, annotation_borderwidth=1,
                row=1, col=1,
            )

        for _ch in consolidation_hits:
            for _bound, _bname in ((_ch["upper"], "今日候選上緣"), (_ch["lower"], "今日候選下緣")):
                fig.add_hline(
                    y=_bound, line_dash="dash", line_color="#A78BFA", line_width=1.4,
                    annotation_text=f" 📦 {_bname} {_bound} ",
                    annotation_position="top left",
                    annotation_font=dict(color="#EDE9FE", size=12),
                    annotation_bgcolor="rgba(46, 16, 101, 0.85)",
                    annotation_bordercolor="#A78BFA", annotation_borderwidth=1,
                    row=1, col=1,
                )

        # 第 2 層：三色成交量 + 5日均量
        vol_colors = []
        vol_status_labels = []
        for idx_v, r_v in plot_df.iterrows():
            is_up = r_v['Close'] >= r_v['Open']
            is_burst = pd.notna(r_v['Vol_MA5']) and r_v['Vol_MA5'] > 0 and (r_v['Volume'] >= r_v['Vol_MA5'] * 1.15)
            if is_up and is_burst:
                vol_colors.append('#f59e0b')
                vol_status_labels.append("🔥 爆量紅K攻擊 (量比>=1.15x)")
            elif is_up:
                vol_colors.append('#ff3b5c')
                vol_status_labels.append("🔴 價漲紅K")
            else:
                vol_colors.append('#00e676')
                vol_status_labels.append("🟢 價跌黑K")

        fig.add_trace(go.Bar(
            x=plot_df.index, y=plot_df['Volume'], name="成交量", showlegend=False,
            marker_color=vol_colors, opacity=0.92, customdata=vol_status_labels,
            hovertemplate="成交量: <b>%{y:.1f} 張</b> (%{customdata})<extra></extra>"
        ), row=2, col=1)
        fig.add_trace(go.Scatter(
            x=plot_df.index, y=plot_df['Vol_MA5'], name="5日均量", showlegend=False,
            line=dict(color='#fef08a', width=2),
            hovertemplate="5日均量: %{y:.1f} 張<extra></extra>"
        ), row=2, col=1)

        # 第 3 層：MACD + 純圖標活叉/死叉
        m_colors = ['#ff3b5c' if x > 0 else '#00e676' for x in plot_df['MACD_Hist']]
        fig.add_trace(go.Bar(x=plot_df.index, y=plot_df['MACD_Hist'], name="MACD柱", showlegend=False, marker_color=m_colors, hovertemplate="MACD柱: %{y:.2f}<extra></extra>"), row=3, col=1)
        fig.add_trace(go.Scatter(x=plot_df.index, y=plot_df['DIF'], name="DIF快線", showlegend=False, line=dict(color='#828fff', width=1.8), hovertemplate="DIF快線: %{y:.2f}<extra></extra>"), row=3, col=1)
        fig.add_trace(go.Scatter(x=plot_df.index, y=plot_df['DEA'], name="DEA慢線", showlegend=False, line=dict(color='#facc15', width=1.8), hovertemplate="DEA慢線: %{y:.2f}<extra></extra>"), row=3, col=1)

        macd_gold = plot_df[macd_gold_cond]
        macd_dead = plot_df[macd_dead_cond]
        if not macd_gold.empty:
            fig.add_trace(go.Scatter(
                x=macd_gold.index, y=macd_gold['DIF'], mode='markers', name="MACD活叉", showlegend=False,
                marker=dict(symbol='triangle-up', size=12, color='#fde047', line=dict(color='#000000', width=1.2)),
                hovertemplate="<b>🔥【MACD 黃金活叉】</b>DIF 向上突破 DEA (波段轉強)<extra></extra>"
            ), row=3, col=1)
        if not macd_dead.empty:
            fig.add_trace(go.Scatter(
                x=macd_dead.index, y=macd_dead['DIF'], mode='markers', name="MACD死叉", showlegend=False,
                marker=dict(symbol='triangle-down', size=12, color='#828fff', line=dict(color='#000000', width=1.2)),
                hovertemplate="<b>❄️【MACD 死亡交叉】</b>DIF 向下跌破 DEA (波段轉弱)<extra></extra>"
            ), row=3, col=1)

        # 第 4 層：KD + 純圖標活叉/死叉
        fig.add_trace(go.Scatter(x=plot_df.index, y=plot_df['K'], name="K值", showlegend=False, line=dict(color='#ffffff', width=1.8), hovertemplate="K值: %{y:.1f}<extra></extra>"), row=4, col=1)
        fig.add_trace(go.Scatter(x=plot_df.index, y=plot_df['D'], name="D值", showlegend=False, line=dict(color='#facc15', width=1.8), hovertemplate="D值: %{y:.1f}<extra></extra>"), row=4, col=1)
        fig.add_hline(y=80, line_dash="dot", line_color="rgba(239, 68, 68, 0.5)", row=4, col=1)
        fig.add_hline(y=20, line_dash="dot", line_color="rgba(16, 185, 129, 0.5)", row=4, col=1)

        kd_gold = plot_df[kd_gold_cond]
        kd_dead = plot_df[kd_dead_cond]
        if not kd_gold.empty:
            fig.add_trace(go.Scatter(
                x=kd_gold.index, y=kd_gold['K'], mode='markers', name="KD活叉", showlegend=False,
                marker=dict(symbol='triangle-up', size=11, color='#fde047', line=dict(color='#000000', width=1.2)),
                hovertemplate="<b>⚡【KD 黃金活叉】</b>K值向上突破 D值 (短線轉強買點)<extra></extra>"
            ), row=4, col=1)
        if not kd_dead.empty:
            fig.add_trace(go.Scatter(
                x=kd_dead.index, y=kd_dead['K'], mode='markers', name="KD死叉", showlegend=False,
                marker=dict(symbol='triangle-down', size=11, color='#828fff', line=dict(color='#000000', width=1.2)),
                hovertemplate="<b>❄️【KD 死亡交叉】</b>K值向下跌破 D值 (短線轉弱調節)<extra></extra>"
            ), row=4, col=1)

        # 第 5 層：RSI (14) + 底背離
        fig.add_trace(go.Scatter(
            x=plot_df.index, y=plot_df['RSI'], name="RSI(14)", showlegend=False,
            line=dict(color='#c084fc', width=2),
            fill='tozeroy', fillcolor='rgba(192, 132, 252, 0.08)',
            customdata=resonance_hover_texts,
            hovertemplate="RSI(14): <b>%{y:.1f}</b><br>🔗 當日連動: <b>%{customdata}</b><extra></extra>"
        ), row=5, col=1)
        fig.add_hline(y=80, line_dash="dash", line_color="#ef4444", annotation_text="80 過熱", annotation_position="top right", annotation_font=dict(color="#ef4444", size=10), row=5, col=1)
        fig.add_hline(y=50, line_dash="dot", line_color="#8a8f98", row=5, col=1)
        fig.add_hline(y=40, line_dash="dash", line_color="#10b981", annotation_text="40 背離低接區", annotation_position="bottom right", annotation_font=dict(color="#10b981", size=10), row=5, col=1)

        for annotation in fig['layout']['annotations']:
            if annotation['text'].startswith(('📈', '📊', '🌊', '⚡', '🎯')):
                annotation['x'] = 0.0
                annotation['xanchor'] = 'left'
                annotation['y'] = annotation['y'] + 0.012
                annotation['font'] = dict(size=14.5, color='#828fff', family='Microsoft JhengHei')

        macd_max = max(plot_df['DIF'].abs().max(), plot_df['DEA'].abs().max(), plot_df['MACD_Hist'].abs().max(), 1.0) * 1.25
        fig.update_yaxes(range=[-macd_max, macd_max], row=3, col=1)
        fig.update_yaxes(range=[-8, 112], row=4, col=1)
        fig.update_yaxes(range=[5, 98], row=5, col=1)

        fig.update_traces(xaxis="x5")

        fig.update_layout(
            height=1100,
            template="plotly_dark",
            hovermode="x unified",
            spikedistance=-1,
            hoverdistance=-1,
            legend=dict(orientation="h", yanchor="bottom", y=1.05, xanchor="left", x=0, font=dict(size=13, color='#f7f8f8')),
            margin=dict(l=10, r=50, t=40, b=10)
        )
        
        fig.update_xaxes(rangeslider_visible=False)
        fig.update_xaxes(showticklabels=False, row=1, col=1)
        fig.update_xaxes(showticklabels=False, row=2, col=1)
        fig.update_xaxes(showticklabels=False, row=3, col=1)
        fig.update_xaxes(showticklabels=False, row=4, col=1)
        fig.update_xaxes(
            showticklabels=True,
            showspikes=True,
            spikemode="across",
            spikesnap="cursor",
            spikecolor="#facc15",
            spikethickness=1.5,
            spikedash="dash",
            row=5, col=1
        )
        fig.update_yaxes(showspikes=True, spikecolor="#8a8f98", spikethickness=1, spikedash="dot")
        
        st.plotly_chart(
            fig,
            use_container_width=True,
            config={"displayModeBar": False}
        )

        # 圖表下方指標重點摘要（純顯示，不進評分／訊號）
        # 彩色卡片整合原右下均線／MACD／KD 小卡，避免左右重複顯示。
        _summary = indicator_summary(df.tail(10).to_dict("records"))
        if any("資料不足" in _line for _line in _summary["lines"]):
            st.markdown("**📌 指標重點摘要**（MACD／KD／RSI／均線，僅供對照圖表）")
            st.caption(_summary["lines"][0])
        else:
            def _chip_color(text):  # 紅漲綠跌，與橫幅標籤列同一套語言
                if any(k in text for k in ("超買", "過熱")):
                    return "#fbbf24"
                if any(k in text for k in ("死亡交叉", "空頭排列")):
                    return "#4ade80"
                if any(k in text for k in ("超賣", "低檔")):
                    return "#828fff"
                return "#f87171"

            _chips = "".join(
                f'<span style="display:inline-block; margin:2px 4px 2px 0; padding:2px 9px; '
                f'border-radius:999px; border:1px solid {_chip_color(_h)}; '
                f'color:{_chip_color(_h)}; font-size:12.5px; font-weight:700;">{_h}</span>'
                for _h in _summary["highlights"]
            ) or '<span style="color:#d0d6e0; font-size:13.5px;">近 3 日無新交叉或極端區訊號（現況偏向見下）</span>'
            # 狀態措辭（DIF 在 DEA 上/下），不把狀態講成交叉事件
            _macd = ('<span style="color:#f87171; font-weight:800;">DIF 在 DEA 上（偏多）</span>'
                     if last['DIF'] > last['DEA'] else
                     ('<span style="color:#d0d6e0; font-weight:800;">DIF 與 DEA 持平</span>'
                      if last['DIF'] == last['DEA'] else
                      '<span style="color:#4ade80; font-weight:800;">DIF 在 DEA 下（偏空）</span>'))
            _kd = ('<span style="color:#f87171; font-weight:800;">K 在 D 上</span>'
                   if last['K'] > last['D'] else
                   ('<span style="color:#d0d6e0; font-weight:800;">K 與 D 持平</span>'
                    if last['K'] == last['D'] else
                    '<span style="color:#4ade80; font-weight:800;">K 在 D 下</span>'))
            _kd_zone = (' <span style="color:#fbbf24;">超買區</span>' if last['K'] >= 80 else
                        (' <span style="color:#828fff;">超賣區</span>' if last['K'] <= 20 else ''))
            _rsi_color = "#fbbf24" if last['RSI'] > 80 else ("#4ade80" if last['RSI'] < 40 else "#facc15")
            _rsi_zone = "過熱" if last['RSI'] > 80 else ("低檔" if last['RSI'] < 40 else "中性")
            st.markdown(f"""
            <div style="background-color:#0f1011; padding:12px 16px; border-radius:10px;
                        border:1px solid #23252a; border-left:5px solid #828fff;
                        font-size:13.5px; line-height:1.9; color:#d0d6e0;">
                <b style="color:#f7f8f8; font-size:15px;">📌 指標重點摘要</b>
                <span style="color:#d0d6e0; font-size:13px;">（MACD／KD／RSI／均線，僅供對照圖表）</span><br>
                {_chips}<br>
                <b>指標：</b> MACD: {_macd} | KD: {_kd}
                <span style="color:#d0d6e0;">K={last['K']:.1f}／D={last['D']:.1f}</span>{_kd_zone}
                | RSI(14): <span style="color:{_rsi_color}; font-weight:800;">{last['RSI']:.1f}（{_rsi_zone}）</span><br>
                <b>均線：</b> 5MA: <span style="color:orange; font-weight:700;">{round(last['MA5'], 1)}</span>
                | 10MA: <span style="color:#828fff; font-weight:700;">{round(last['MA10'], 1)}</span>
                | 20MA: <span style="color:violet; font-weight:700;">{round(last['MA20'], 1)}</span>
            </div>
            """, unsafe_allow_html=True)

    with col_telemetry:
        # 1. 買賣掛單監控
        st.subheader("買賣掛單監控")
        col_b, col_a = st.columns(2)
        with col_b:
            st.metric("🟢 最佳委買價", f"{round(bid_p, 2)} 元" if bid_p > 0 else "—（無即時資料）")
            st.caption(f"掛單量: {int(bid_s)} 張" if bid_s > 0 else "無即時掛單資料")
        with col_a:
            st.metric("🔴 最佳委賣價", f"{round(ask_p, 2)} 元" if ask_p > 0 else "—（無即時資料）")
            st.caption(f"掛單量: {int(ask_s)} 張" if ask_s > 0 else "無即時掛單資料")

        total_size = bid_s + ask_s
        if total_size > 0:
            b_percent = round((bid_s / total_size) * 100, 1)
            st.write(f"委買比例: `{b_percent}%` vs 委賣比例: `{100-b_percent}%`")
            st.progress(b_percent / 100)
        else:
            st.write("委買／委賣比例：無即時掛單資料（中性顯示 `50.0%` / `50.0%`）")
            st.progress(0.5)
        st.caption("ℹ️ 掛單盤中約每 60 秒更新一次；休市或無即時掛單時顯示的 50%／50% 只是中性預設，不代表買賣力道相等。")

        # 2. 量能動態診斷
        st.divider()
        st.subheader("量能動態診斷")
        
        col_v1, col_v2, col_v3 = st.columns(3)
        with col_v1:
            st.metric("今日成交量 (張)", f"{int(today_volume):,}")
        with col_v2:
            st.metric("5日均量 (張)", f"{int(vol_ma5):,}")
        with col_v3:
            delta_color = "normal" if vol_ratio_pct > 115 else ("inverse" if vol_ratio_pct < 70 else "off")
            st.metric("量能佔比", f"{vol_ratio_pct}%", delta=f"{round(vol_ratio_pct-100, 1)}%", delta_color=delta_color)
            
        custom_diagnostic_card(vol_diag_card_info[0], vol_diag_card_info[1], vol_diag_card_info[2])

        # 3. 關鍵支撐位與技術狀態 (🌟 內建反當沖純價格結構與 ATR 支撐引擎，免去其他地方貼函數！)
        st.divider()
        st.subheader("關鍵支撐位與技術指標")
        
        # 直接計算並覆蓋 weighted_support，下方 3-3-4 建倉與 AI 戰略官會自動同步使用此新支撐！
        weighted_support, support_logic_str = calculate_structural_support(df)
        buffer_pct = round(((current_price - weighted_support) / current_price) * 100, 2) if current_price > 0 else 0.0
        
        if current_price >= weighted_support:
            custom_diagnostic_card(
                "🛡️ 關鍵結構支撐位",
                f"🟢 支撐守住 ({weighted_support} 元) ｜ 📏 安全緩衝：+{buffer_pct}%\n"
                f"📐 結構依據：{support_logic_str}\n"
                f"💡 診斷：已剔除當沖虛胖量能干擾，收盤價穩守於波段留倉結構之上，趨勢健康！",
                "success"
            )
        else:
            custom_diagnostic_card(
                "🛡️ 關鍵結構支撐位",
                f"🔴 支撐失守 ({weighted_support} 元) ｜ 📏 跌破深度：{buffer_pct}%\n"
                f"📐 結構依據：{support_logic_str}\n"
                f"💡 診斷：收盤實質擊穿波段留倉成本與合理波動下限，多頭結構破壞，切忌盲目接刀！",
                "error"
            )

        has_divergence = False
        if len(df) >= 10:
            past_min_close = df.iloc[-10:-1]['Close'].min()
            past_min_rsi = df.iloc[-10:-1]['RSI'].min()
            if (current_price <= past_min_close) and (last['RSI'] > past_min_rsi) and (last['RSI'] < 40):
                has_divergence = True
        
        if has_divergence:
            custom_diagnostic_card("🔥 偵測到【低檔底背離】", "股價創波段新低但 RSI 拒絕破底，下跌力竭、大戶低吸，醞釀強彈！", "warning")

    # ===【安插位置：均線分析診斷卡片內部】===
    # 1. 執行葛蘭碧檢測（使用 app.py 主線 DataFrame: df）
    granville_results = detect_granville_signals(df)

    # 2. 若有符合的葛蘭碧法則，以精美 Dark Mode 徽章卡片呈現
    with st.expander(f"葛蘭碧＋型態偵測｜葛蘭碧 {len(granville_results)} 條・型態 {len(pattern_hits)} 個・整理候選 {len(consolidation_hits)} 個", expanded=bool(granville_results or pattern_hits or consolidation_hits)):
        st.markdown("#### 🧭 葛蘭碧法則位階偵測（八條：①②③④買進・⑤⑥⑦賣出・⑧警示，僅附加標註）")
        if not granville_results:
            st.caption("目前未觸發任何葛蘭碧法則。")
        if granville_results:
            for sig in granville_results:
                sig_border = sig.get("color", "#828fff")
                st.markdown(
                    f"""
                    <div style="background-color: #141516; border-left: 5px solid {sig_border}; border-top: 1px solid #23252a; border-right: 1px solid #23252a; border-bottom: 1px solid #23252a; padding: 10px 14px; border-radius: 8px; margin-top: 8px; margin-bottom: 8px;">
                        <span style="color: {sig_border}; font-weight: 800; font-size: 15px; display: block; margin-bottom: 4px;">
                            {sig['badge']}
                        </span>
                        <p style="color: #f7f8f8; margin: 0; font-size: 13.5px; line-height: 1.55;">
                            {sig['detail']}
                        </p>
                    </div>
                    """,
                    unsafe_allow_html=True
                )
        # ==============================================================================
        # 型態反轉偵測卡片（葛蘭碧卡片下方，純顯示輔助、非買賣訊號）
        st.markdown("#### 📐 型態反轉偵測（M頂／W底／圓弧頂／圓弧底，僅供參考）")
        st.caption(
            "白話看方向：W底＝偏漲（跌深後兩次跌不破同一個低點，等帶量站上頸線）；"
            "圓弧底＝偏漲（低檔慢慢彎成碗、賣壓漸退，等帶量站上頸線）；"
            "M頂＝偏跌（漲高後兩次衝不過同一個高點，怕跌破頸線）；"
            "圓弧頂＝偏跌（高檔慢慢彎成倒碗、買方力道漸弱，怕跌破頸線）。\n"
            "偏漲≠一定漲、偏跌≠一定跌；未突破／跌破頸線前不進場，都只是觀察，不是買賣訊號。"
            "頸線是關鍵分界，目標價只是等距測幅、僅供參考。"
        )
        if not pattern_hits:
            st.caption("目前未偵測到成形中之反轉型態（M頂／W底看近 60 日、圓弧頂／圓弧底看近 120 日）。")
        for dp in pattern_hits:
            dp_label = {"W_BOTTOM": "底① / 底②", "M_TOP": "頂① / 頂②",
                        "ROUNDED_BOTTOM": "左緣（頸線）/ 弧底",
                        "ROUNDED_TOP": "左緣（頸線）/ 弧頂"}.get(dp["type"], "型態點")
            st.markdown(
                f"""
                <div style="background-color: #141516; border-left: 5px solid {dp['color']}; border-top: 1px solid #23252a; border-right: 1px solid #23252a; border-bottom: 1px solid #23252a; padding: 12px 16px; border-radius: 8px; margin-top: 8px; margin-bottom: 8px;">
                    <span style="color: {dp['color']}; font-weight: 800; font-size: 15.5px; display: block; margin-bottom: 6px;">{dp['badge']}</span>
                    <div style="color: #f7f8f8; font-size: 13.5px; line-height: 1.65;">
                        • <b>白話方向</b>：{dp.get('direction', '方向未定')}<br>
                        • <b>{dp_label}</b>：{dp['p1']} 元 ／ {dp['p2']} 元<br>
                        • <b>頸線位置</b>：{dp['neckline']} 元 ｜ <b>等距目標價</b>：{dp['target']} 元<br>
                        • <b>量能確認</b>：{dp['vol_note']}<br>
                        • <b>型態解讀</b>：{dp['detail']}<br>
                        • <i>型態偵測為顯示輔助，未經回測驗證，非買賣訊號。</i>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        # 整理型態候選卡片（試做純顯示，不加分、不推播、非買賣訊號）
        st.markdown("#### 📦 整理型態候選（箱形／上升・下降三角形，試做僅供參考）")
        st.caption(
            "白話看方向：上升三角形＝偏漲（上緣不動、低點一直墊高，等突破上緣）；"
            "下降三角形＝偏跌（下緣不動、高點一直降低，怕跌破下緣）；"
            "箱形＝方向未定（在固定上下緣之間來回，突破上緣偏漲、跌破下緣偏跌）。\n"
            "偏漲≠一定漲、偏跌≠一定跌；未突破／跌破邊界前不進場。這裡只標「候選」，"
            "未經回測驗證，不加分、不推播；等收盤有效突破／跌破邊界並站穩，才有方向。"
        )
        if not consolidation_hits:
            st.caption("目前未偵測到整理型態候選（看近 25~70 日，每側邊界至少碰 3 次才標）。")
        for _ch in consolidation_hits:
            st.markdown(
                f"""
                <div style="background-color: #141516; border-left: 5px solid {_ch['color']}; border-top: 1px solid #23252a; border-right: 1px solid #23252a; border-bottom: 1px solid #23252a; padding: 12px 16px; border-radius: 8px; margin-top: 8px; margin-bottom: 8px;">
                    <span style="color: {_ch['color']}; font-weight: 800; font-size: 15.5px; display: block; margin-bottom: 6px;">{_ch['badge']}</span>
                    <div style="color: #f7f8f8; font-size: 13.5px; line-height: 1.65;">
                        • <b>白話方向</b>：{_ch.get('direction', '方向未定')}<br>
                        • <b>上緣／下緣</b>：{_ch['upper']} 元（碰 {_ch['upper_touches']} 次）／ {_ch['lower']} 元（碰 {_ch['lower_touches']} 次）<br>
                        • <b>量能註記</b>：{_ch['vol_note']}<br>
                        • <b>型態解讀</b>：{_ch['detail']}<br>
                        • <i>整理型態為試做顯示輔助，未經回測驗證，非買賣訊號。</i>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
    # 🌟 【第 3 層：全寬深度決策戰情室】
    # ==============================================================================
    st.divider()
    st.subheader("量能流向與基本面（毛利・法人・營收）")
    
    col_chip_card, col_fin_card = st.columns(2)
    
    with col_chip_card:
        chip_results = get_volume_flow_card(df)
        custom_diagnostic_card(
            chip_results["inst_status"],
            "【量能流向診斷（漲跌日量能差正規化，非法人買賣超）】\n\n"
            f"🚀 近 5 日量能流向： {chip_results['net_buy_5d']}\n"
            f"📊 近 10 日量能流向： {chip_results['net_buy_10d']}\n\n"
            f"💡 解讀： {chip_results['major_force_status']}",
            chip_results["inst_card_type"]
        )

    with col_fin_card:
        fin_trend = get_financial_margin_trend(clean_sid)
        if a_data:
            eps_val = a_data.get('EPS', 'N/A')
            roe_val = a_data.get('ROE', 'N/A')
            pe_val = a_data.get('本益比', 'N/A')   
            debt_val = a_data.get('負債比')
            inst_hold = a_data.get('法人持股')
            debt_text = f"{round(debt_val, 1)}%" if (debt_val and isinstance(debt_val, (int, float)) and debt_val != 0) else "N/A"
            
            ann_gm_str = " ➔ ".join([f"{k[-2:]}年:{v}%" for k, v in fin_trend["annual_gm_dict"].items()]) if fin_trend["annual_gm_dict"] else f"最新: {fin_trend['latest_gm']}"
            card_color = "success" if fin_trend["is_long_term_growth"] else "warning"

            custom_diagnostic_card(
                f"🏢 核心財報與毛利趨勢：{fin_trend['status_tag']}",
                f"📈 歷年毛利率軌跡： {ann_gm_str}\n"
                f"🎯 跨年成長診斷： {fin_trend['diagnosis_text']}\n"
                f"───────────────\n"
                f"👥 法人大戶持股比： {round(inst_hold, 1) if (inst_hold and isinstance(inst_hold, (int,float))) else '0.0'}%  |  💵 預估年化 EPS： {eps_val} 元\n"
                f"📊 股東權益報酬 ROE： {roe_val}  |  ⚡ 預估本益比 PE： {pe_val} 倍\n"
                f"⚖️ 企業負債比率： {debt_text}",
                card_color
            )
            
            if fin_trend["annual_gm_dict"] or fin_trend["quarterly_gm_dict"]:
                with st.expander("毛利率對照圖｜跨年度 vs 近四季"):
                    t_col1, t_col2 = st.columns(2)
                    with t_col1:
                        st.caption("📅 近幾年【整年度】毛利率趨勢 (%)")
                        if fin_trend["annual_gm_dict"]:
                            st.bar_chart(pd.Series(fin_trend["annual_gm_dict"], name="年度毛利率(%)"))
                    with t_col2:
                        st.caption("📆 最近四季【單季】毛利率波動 (%)")
                        if fin_trend["quarterly_gm_dict"]:
                            st.line_chart(pd.Series(fin_trend["quarterly_gm_dict"], name="單季毛利率(%)"))

    # 🗓️ 每日自動資訊＋🏦 三大法人買賣超合併一卡（FinMind 真實資料，
    # 不用 AI、不吃 token，唯讀顯示、不進評分；避免兩卡重複講法人合計）
    # 版面：左價格/營收、右法人表格，數字靠右、正負紅綠一致（台股紅漲綠跌）
    _fm = get_finmind_institutional(clean_sid)
    _rev = get_finmind_month_revenue(clean_sid)

    def _signed(v, unit="張"):
        _c = "#f87171" if v > 0 else ("#4ade80" if v < 0 else "#d0d6e0")
        return f'<span style="color:{_c}; font-weight:700;">{v:+,.0f} {unit}</span>'

    def _signed_pct(v):
        if v is None:
            return '<span style="color:#d0d6e0;">—</span>'
        _c = "#f87171" if v > 0 else ("#4ade80" if v < 0 else "#d0d6e0")
        return f'<span style="color:{_c}; font-weight:700;">{v:+.1f}%</span>'

    _price_c = "#f87171" if diff > 0 else ("#4ade80" if diff < 0 else "#f7f8f8")
    _left = (f'<div style="color:#d0d6e0; font-size:13px;">價格變化</div>'
             f'<div style="font-size:22px; font-weight:800; color:{_price_c};">'
             f'{round(current_price, 2):,.2f} <span style="font-size:15px;">{diff:+.2f} / {diff_pct:+.2f}%</span></div>')
    if _rev.get("ok"):
        _r = _rev["summary"]
        _left += (f'<div style="color:#d0d6e0; font-size:13px; margin-top:10px;">'
                  f'月營收 {_r["year"]}/{_r["month"]:02d}（FinMind）</div>'
                  f'<div style="font-size:19px; font-weight:800; color:#f7f8f8;">{_r["revenue"] / 1e8:,.1f} 億元</div>'
                  f'<div style="font-size:14px;">月增 {_signed_pct(_r["mom_pct"])}／年增 {_signed_pct(_r["yoy_pct"])}</div>')
    else:
        _left += f'<div style="margin-top:10px; color:#d0d6e0;">月營收：暫時取不到（{_rev.get("error", "未知原因")}）</div>'

    if _fm.get("ok"):
        _s = _fm["summary"]
        _rows = "".join(
            f'<tr><td style="padding:4px 8px; color:#f7f8f8;">{_label}</td>'
            f'<td style="padding:4px 8px; text-align:right;">{_signed(_v)}</td>'
            f'<td style="padding:4px 8px; text-align:right;">{_signed(_v5)}</td></tr>'
            for _label, _v, _v5 in (
                ("外資（含外資自營）", _s['foreign_lots'], _s['foreign_5d_lots']),
                ("投信", _s['trust_lots'], _s['trust_5d_lots']),
                ("自營商（自行＋避險）", _s['dealer_lots'], _s['dealer_5d_lots']),
                ("三大法人合計", _s['total_lots'], _s['total_5d_lots']),
            ))
        _right = (f'<table style="width:100%; border-collapse:collapse; font-size:14.5px;">'
                  f'<tr><th style="text-align:left; padding:4px 8px; color:#d0d6e0;">三大法人</th>'
                  f'<th style="text-align:right; padding:4px 8px; color:#d0d6e0;">{_s["date"]}</th>'
                  f'<th style="text-align:right; padding:4px 8px; color:#d0d6e0;">近 {_s["days"]} 日累計</th></tr>'
                  f'{_rows}</table>')
        _subtitle = f'法人資料日 {_s["date"]}・來源 FinMind・平日約 20:00 更新，盤中多為前一交易日'
    else:
        _right = f'<div style="color:#d0d6e0;">三大法人買賣超（FinMind）：暫時取不到（{_fm.get("error", "未知原因")}），不影響其他功能。</div>'
        _subtitle = '來源 FinMind・法人資料平日約 20:00 更新'

    st.markdown(f"""
    <div style="background-color:#141516; border-left:6px solid #5e6ad2; border-top:1px solid #23252a;
                border-right:1px solid #23252a; border-bottom:1px solid #23252a; padding:14px 18px;
                border-radius:8px; margin-bottom:10px;">
        <div style="color:#828fff; font-size:19px; font-weight:900;">每日自動資訊（{today_tw().isoformat()}）・三大法人買賣超</div>
        <div style="color:#d0d6e0; font-size:13px; margin:2px 0 10px 0;">{_subtitle}・唯讀參考、不進評分・不用 AI、不吃 token</div>
        <div style="display:flex; flex-wrap:wrap; gap:18px;">
            <div style="flex:1 1 240px; min-width:220px;">{_left}</div>
            <div style="flex:2 1 380px; min-width:260px;">{_right}</div>
        </div>
        <div style="color:#d0d6e0; font-size:13.5px; margin-top:10px;">
            白話看：正數（紅）＝買超、負數（綠）＝賣超；僅供對照量能流向，不影響訊號與評分，想看新聞點下方連結。
        </div>
    </div>
    """, unsafe_allow_html=True)
    # 外部連結只放主卡下方一處（側欄不再重複），3 個一列避免擠壓
    _links = build_search_links(clean_sid, display_name)
    for _i in range(0, len(_links), 3):
        _link_cols = st.columns(3)
        for _col, (_label, _url) in zip(_link_cols, _links[_i:_i + 3]):
            _col.link_button(_label, _url, use_container_width=True)

    # 風報比與 3-3-4 建倉試算
    st.divider()
    st.subheader("實戰買進決策與風報比試算")
    
    ma5_val = round(float(last['MA5']), 2) if pd.notna(last['MA5']) else current_price
    ma20_val = round(float(last['MA20']), 2) if pd.notna(last['MA20']) else current_price
    ma60_val = round(float(last['MA60']), 2) if pd.notna(last['MA60']) else current_price
    
    bias_20 = round(((current_price - ma20_val) / ma20_val) * 100, 2) if ma20_val > 0 else 0.0
    ma_max = max(ma5_val, float(last['MA10']), ma20_val)
    ma_min = min(ma5_val, float(last['MA10']), ma20_val)
    ma_spread_pct = round(((ma_max - ma_min) / ma_min) * 100, 2) if ma_min > 0 else 99.0
    
    high_60d = round(float(df.tail(60)['High'].max()), 2)
    # B 案：結構分水嶺（60MA，可在現價上方）與下檔支撐分開。
    # 下檔支撐候選取現價下方至少 1% 的最近者；找不到就不適用，不用 1% 下限造假。
    ma240_val = round(float(last['MA240']), 2) if 'MA240' in last and pd.notna(last['MA240']) else None
    low_60d = round(float(df.tail(60)['Low'].min()), 2)
    downside_support, downside_name = find_downside_support(current_price, {
        "結構支撐": weighted_support, "20MA": ma20_val, "60MA": ma60_val,
        "240MA": ma240_val, "近60日波段低點": low_60d})
    _rr = risk_reward(current_price, high_60d, downside_support)
    upside_pct, downside_pct, rr_ratio = _rr["upside_pct"], _rr["downside_pct"], _rr["rr"]
    rr_text = ("1 : <0.01" if rr_ratio == 0 else f"1 : {rr_ratio}") if rr_ratio is not None else "不適用"
    _struct_state = "守住" if current_price >= weighted_support else "失守"

    col_rr, col_entry = st.columns(2)
    with col_rr:
        if bias_20 > 15.0:
            rr_tag = "⚠️ 短線正乖離過大（嚴禁追高）"
            rr_color = "error"
        elif ma_spread_pct <= 3.0 and current_price >= ma20_val:
            rr_tag = "🌟 均線極致糾結突破（黃金起漲點）"
            rr_color = "success"
        elif rr_ratio is not None and rr_ratio >= 2.0 and current_price >= weighted_support:
            rr_tag = f"✅ 風報比極佳（盈虧比 {rr_text}）"
            rr_color = "success"
        elif rr_ratio is None:
            rr_tag = "⚖️ 風報比不適用（無下檔支撐或上檔空間<=0）"
            rr_color = "info"
        else:
            rr_tag = f"⚖️ 區間博弈位階（盈虧比 {rr_text}）"
            rr_color = "info"

        _up_line = (f"🎯 上檔前高空間 ({high_60d}元)： +{upside_pct}%"
                    if upside_pct is not None else f"🎯 上檔前高 ({high_60d}元)：已無空間（<=0）")
        _down_line = (f"🛡️ 下檔防線風險（{downside_name} {downside_support}元）： -{downside_pct}%"
                      if downside_support is not None else "🛡️ 下檔防線：找不到現價下方至少 1% 的支撐")
        custom_diagnostic_card(
            f"📐 位階與風報比：{rr_tag}",
            f"📏 月線乖離率 (20MA BIAS)： {bias_20:+.2f}%  |  🔗 均線糾結度： {ma_spread_pct}%\n"
            f"{_up_line}  |  {_down_line}\n"
            f"🧭 結構分水嶺 ({weighted_support}元)：{_struct_state}（與下檔支撐分開看）\n"
            f"💡 實戰判定： {'均線糾結壓縮完成，具備波段爆發力！' if ma_spread_pct <= 3.0 else ('正乖離過熱，建議等待拉回月線再佈局。' if bias_20 > 15 else '盈虧比大於 2 倍時具高期望值；跌破下檔支撐就停損。')}",
            rr_color
        )

    with col_entry:
        _staged = staged_entry(current_price, ma5_val, ma20_val, downside_support)
        if _staged["p3"] is None:
            _entry_body = ("找不到現價下方至少 1% 的下檔支撐，3-3-4 試算不適用。\n"
                           f"先等站回結構分水嶺 {weighted_support} 元，或等下方支撐形成再分批。")
        else:
            _entry_body = (
                f"🥇 第一批試單 (30% 資金・5MA／現價試單)： 約 {_staged['p1']} 元\n"
                f"🥈 第二批加碼 (30% 資金)： 約 {_staged['p2']} 元\n"
                f"🥉 第三批重倉 (40% 資金・下檔支撐 {downside_name})：約 {_staged['p3']} 元\n"
                f"🛑 鐵血停損線 (收盤實質跌破下檔支撐 3%)： {_staged['stop']} 元")
        custom_diagnostic_card(
            "🪜 3-3-4 機構分批建倉與停損試算",
            _entry_body,
            "warning"
        )

    # ==========================================================================
    # 🧬 互動展開面板：K 線雙胞胎潛力股檢索器（含目標鎖定與全市場雙字典名稱正規化）
    # ==========================================================================
    with st.expander(f"K 線雙胞胎｜與 {display_name} 線型相似"):
        st.caption("利用 Z-Score 型態比對與時光機基因回推，在全市場尋找起漲前蓄勢或走勢高度同步的雙胞胎標的，並透過疊圖直接比對走勢！")
        
        # 使用 st.form 避免調整下拉選單或滑動條時觸發頁面重跑而跳回預設股
        with st.form(key="kline_twins_search_form", border=False):
            col_ex1, col_ex2, col_ex3 = st.columns(3)
            with col_ex1:
                match_mode = st.selectbox(
                    "比對策略模式", 
                    ["時光機：比對起漲前蓄勢段 (Lag 10天)", "同步型態：比對當下近20日走勢"],
                    index=0
                )
            with col_ex2:
                comparison_window = st.slider("比對天數 (Window)", min_value=10, max_value=40, value=20, step=5)
            with col_ex3:
                st.write("")
                st.write("")
                search_button = st.form_submit_button("🚀 開始全市場掃描雙胞胎", use_container_width=True)

        # 🔒 鎖定使用者當前檢視的目標股票，防止點擊按鈕重跑時跳回 2330
        if not search_button:
            st.session_state["twins_locked_target"] = display_name
        active_target_str = str(st.session_state.get("twins_locked_target", display_name)).strip()

        if search_button:
            import re
            import pandas as pd
            import plotly.graph_objects as go

            # 1. 同時載入全市場字典與自選股字典，建立統一的「純代號 -> 純中文名稱」與「純代號 -> YF後綴代號」映射表
            raw_dicts = []
            for fn_name in ("load_full_market", "load_stock_dict"):
                if fn_name in globals() and callable(globals()[fn_name]):
                    try:
                        d_obj = globals()[fn_name]()
                        if isinstance(d_obj, dict):
                            raw_dicts.append(d_obj)
                    except Exception:
                        pass
            if "DEFAULT_STOCKS" in globals() and isinstance(globals()["DEFAULT_STOCKS"], dict):
                raw_dicts.append(globals()["DEFAULT_STOCKS"])

            code_to_name = {}
            code_to_yf = {}
            for d in raw_dicts:
                for k, v in d.items():
                    k_str = str(k).strip()
                    v_str = str(v.get("name") or v.get("名稱") or "") if isinstance(v, dict) else str(v).strip()
                    
                    m_code = re.match(r'^([0-9]{4,6}[A-Za-z]?)', k_str) or re.search(r'([0-9]{4,6}[A-Za-z]?)', v_str)
                    if not m_code:
                        continue
                    c_code = m_code.group(1)
                    
                    if ".TWO" in k_str.upper() or ".TWO" in v_str.upper():
                        code_to_yf[c_code] = f"{c_code}.TWO"
                    elif c_code not in code_to_yf:
                        code_to_yf[c_code] = f"{c_code}.TW"
                        
                    for text_cand in (v_str, k_str):
                        cleaned = re.sub(r'(?i)' + re.escape(c_code) + r'(\.TWO|\.TW)?', '', text_cand)
                        cleaned = re.sub(r'(?i)\.TWO|\.TW', '', cleaned)
                        cleaned = cleaned.replace('(', '').replace(')', '').replace('（', '').replace('）', '').strip()
                        if cleaned and cleaned != c_code and cleaned != "潛力標的":
                            code_to_name[c_code] = cleaned
                            break

            # 2. 直接從鎖定的戰情室標題 (active_target_str) 萃取目標股號與名稱，徹底排除 clean_sid 干擾
            m_target = re.search(r'([0-9]{4,6}[A-Za-z]?)', active_target_str)
            target_clean = m_target.group(1) if m_target else active_target_str.split('.')[0].split()[0]
            
            # 萃取目標股票的純中文名稱
            target_pure_name = code_to_name.get(target_clean, "")
            if not target_pure_name:
                tmp_t = re.sub(r'(?i)' + re.escape(target_clean) + r'(\.TWO|\.TW)?', '', active_target_str)
                target_pure_name = tmp_t.replace('(', '').replace(')', '').replace('（', '').replace('）', '').strip()
            
            target_display_label = f"{target_clean} ({target_pure_name})" if target_pure_name else target_clean
            target_ticker = code_to_yf.get(target_clean, f"{target_clean}.TW")

            with st.spinner(f"正在從全市場候選池計算與 {target_display_label} 的型態相關係數..."):
                # 建立候選清單並強制排除目標股票自身
                all_candidates = [
                    yf_sym for c_code, yf_sym in code_to_yf.items()
                    if c_code != target_clean
                ][:300]
                
                lag_val = 10 if "時光機" in match_mode else 0
                
                twins_results, target_norm_series, twins_norm_dict, raw_close_df = find_kline_twins_with_data(
                    target_sid=target_ticker,
                    candidate_tickers=all_candidates,
                    window=comparison_window,
                    lag_days=lag_val,
                    top_n=5
                )

            if twins_results:
                filtered_twins = [item for item in twins_results if item["symbol"].split('.')[0] != target_clean]
                
                if filtered_twins:
                    st.success(f"✨ 成功找到 {len(filtered_twins)} 檔與【{target_display_label}】型態高度神似的潛在標的！")
                    
                    # 3. 整理表格資料（統一為「代號 (純中文名稱)」，絕不重複股號）
                    display_results = []
                    for item in filtered_twins:
                        sym_clean = item["symbol"].split('.')[0]
                        pure_name = code_to_name.get(sym_clean, "")
                        display_str = f"{sym_clean} ({pure_name})" if pure_name else sym_clean

                        display_results.append({
                            "股票代號": display_str,
                            "相似度 (%)": item["similarity"],
                            "現價 (元)": item["price"],
                            "5日均量 (張)": item["vol_ma5"],
                            "季線乖離 (%)": item["ma60_buffer"]
                        })
                    
                    df_twins = pd.DataFrame(display_results)
                    st.dataframe(df_twins, use_container_width=True, hide_index=True)

                    # 4. 繪製 Z-Score 標準化型態疊圖對比
                    fig_twins = go.Figure()

                    if target_norm_series is not None:
                        fig_twins.add_trace(go.Scatter(
                            y=target_norm_series,
                            mode='lines',
                            name=f"🎯 目標：{target_display_label}",
                            line=dict(width=3, color='#F59E0B') 
                        ))

                    colors = ['#828fff', '#34D399', '#F43F5E', '#A78BFA', '#FB923C']
                    for idx, item in enumerate(filtered_twins):
                        sym = item["symbol"]
                        sym_clean = sym.split('.')[0]
                        c_norm = twins_norm_dict.get(sym)
                        
                        pure_name = code_to_name.get(sym_clean, "")
                        legend_label = f"{sym_clean} ({pure_name})" if pure_name else sym_clean
                        
                        if c_norm is not None:
                            fig_twins.add_trace(go.Scatter(
                                y=c_norm,
                                mode='lines',
                                name=f"🧬 {legend_label} [{item['similarity']}%]",
                                line=dict(width=1.5, color=colors[idx % len(colors)])
                            ))

                    fig_twins.update_layout(
                        title=dict(
                            text=f"📈 【{target_display_label}】Z-Score 標準化走勢疊圖比對",
                            font=dict(size=15)
                        ),
                        xaxis_title="比對天數序列 (Day 0 ~ N)",
                        yaxis_title="標準化報酬率 (Z-Score)",
                        template="plotly_dark",
                        height=450,
                        margin=dict(l=20, r=20, t=60, b=20),
                        legend=dict(
                            orientation="h", 
                            yanchor="bottom", 
                            y=-0.25,  
                            xanchor="center", 
                            x=0.5
                        )
                    )
                    st.plotly_chart(fig_twins, use_container_width=True)
                else:
                    st.warning("⚠️ 過濾自身後，目前未找到其他符合條件的雙胞胎標的。")
            else:
                st.warning("⚠️ 目前在候選池中未找到符合相似度門檻且站穩 60MA 多頭結構的股票，請嘗試調整比對天數或切換策略模式。")
    # ==========================================================================
    # 🧠 一鍵召喚 Gemini AI 實戰買賣決策官（含持久化儲存與歷史檔案庫）
    # ==========================================================================
    import os
    import json
    import datetime

    AI_HISTORY_FILE = "ai_decision_history.json"

    # 1. 初始化讀取本地歷史檔案庫至 session_state
    if "ai_reports_archive" not in st.session_state:
        if os.path.exists(AI_HISTORY_FILE):
            try:
                with open(AI_HISTORY_FILE, "r", encoding="utf-8") as f:
                    st.session_state["ai_reports_archive"] = json.load(f)
            except Exception:
                st.session_state["ai_reports_archive"] = {}
        else:
            st.session_state["ai_reports_archive"] = {}

    _ai_archive = st.session_state.get("ai_reports_archive", {})
    _ai_cur = _ai_archive.get(display_name)
    _ai_summary = f"本檔報告 {_ai_cur['timestamp'][:10]}" if _ai_cur else "本檔尚無報告"
    with st.expander(f"戰略報告｜{_ai_summary}", expanded=False):
        st.info(rule_template_report(display_name, current_price, diff_pct, ma20_val, bias_20, rsi_val, round(vol_ratio, 2), downside_support, rr_ratio, f"{chip_results['net_buy_5d']} ({chip_results['inst_status']})", fin_trend['status_tag']))
        # 2. 觸發生成新報告按鈕
        if st.button("🧠 （可選）召喚 AI 戰略官加強版報告 (消耗 1 次額度)", use_container_width=True):
            _fp = report_fingerprint(display_name, today_tw().isoformat(), {
                "price": current_price, "ma20": ma20_val, "bias20": bias_20,
                "rsi": rsi_val, "vol_ratio": round(vol_ratio, 2),
                "support": downside_support, "rr": rr_ratio,
                "flow": chip_results['net_buy_5d'], "gm": fin_trend['latest_gm']})
            if should_reuse(st.session_state["ai_reports_archive"].get(display_name), _fp):
                st.toast("♻️ 輸入未實質變化，重用今日報告，未消耗額度")
            else:
              with st.spinner("🤖 黑馬戰略官正在綜合【技術乖離 + 量能流向 + 跨年毛利】進行深度推演..."):
                try:
                    ai_model = genai.GenerativeModel(
                        "gemini-2.5-flash",
                        generation_config={"max_output_tokens": 500, "temperature": 0.2})
                    inst_hold_val = a_data.get('法人持股', 0) if a_data else 0
                    ann_gm_text = " ➔ ".join([f"{k[-2:]}年:{v}%" for k, v in fin_trend["annual_gm_dict"].items()]) if fin_trend["annual_gm_dict"] else f"最新: {fin_trend['latest_gm']}"
                
                    decision_prompt = f"""
                    你現在是『🐎 黑馬雷達』首席量化操盤手。請根據以下【確切已知事實】為吳秉諺產出簡潔犀利的買賣決策報告：
                    - 標的：{display_name}，現價：{current_price} 元（漲跌：{diff_pct}%）
                    - 均線與指標：5MA={ma5_val}, 20MA={ma20_val} (月線乖離率 {bias_20}%), 60MA={ma60_val}, RSI={rsi_val}, 均線糾結度={ma_spread_pct}%
                    - 量價與防線：今日量比={round(vol_ratio, 2)}x ({vol_diag_msg})，結構分水嶺={weighted_support}元（{_struct_state}），下檔支撐={f'{downside_name} {downside_support}元' if downside_support is not None else '無（找不到現價下方至少 1% 的支撐）'}，盈虧比={rr_text}（不適用時不得當買進理由）
                    - 量能流向（非法人買賣超）：近5日{chip_results['net_buy_5d']} ({chip_results['inst_status']})，法人持股={round(inst_hold_val, 1) if isinstance(inst_hold_val, (int, float)) else 0}%
                    - 財報與毛利趨勢：{fin_trend['status_tag']}，歷年毛利={ann_gm_text}，營業利益率={fin_trend['latest_opm']}%，診斷={fin_trend['diagnosis_text']}
                
                    請以繁體中文輸出 3 點結論（不超過 250 字，嚴禁模糊推測）：
                    1. 【多空位階總評】：（明確給出：積極買進 / 拉回分批佈局 / 觀望勿追 / 逢高減碼）
                    2. 【核心判斷依據】：（結合毛利保護傘、籌碼鎖碼與乖離率說明原因）
                    3. 【具體操作紀律】：（給出進場參考價、加碼條件與鐵血停損價）
                    """
                    ai_resp = call_ai_with_timeout(
                        lambda t: ai_model.generate_content(
                            decision_prompt, request_options={"timeout": t}),
                        per_attempt_timeout=90, total_timeout=120)
                
                    # 取得台灣時間戳記 (UTC+8)
                    tw_time = now_tw().strftime("%Y-%m-%d %H:%M:%S")
                
                    # 寫入記憶庫與本地 JSON 檔案
                    report_entry = {
                        "stock": display_name,
                        "price": current_price,
                        "timestamp": tw_time,
                        "content": ai_resp.text, "fingerprint": _fp
                    }
                    st.session_state["ai_reports_archive"][display_name] = report_entry
                
                    try:
                        with open(AI_HISTORY_FILE, "w", encoding="utf-8") as f:
                            json.dump(st.session_state["ai_reports_archive"], f, ensure_ascii=False, indent=2)
                    except Exception:
                        pass
                except Exception as ex:
                    st.error(f"AI 決策官連線異常：{ex}")

        # 3. 常駐顯示當前股票已產出的決策報告（不因畫面重整或操作其他按鈕而消失）
        current_saved_report = st.session_state.get("ai_reports_archive", {}).get(display_name)
        if current_saved_report:
            st.info(
                f"🕒 **報告產出時間**：{current_saved_report['timestamp']} ｜ **當下基準價**：{current_saved_report['price']} 元\n\n"
                f"{current_saved_report['content']}"
            )
        
            # 提供單一股票報告本機下載按鈕
            single_txt = (
                f"【🐎 黑馬雷達 AI 戰略官決策報告】\n"
                f"標的：{current_saved_report['stock']}\n"
                f"產出時間：{current_saved_report['timestamp']}\n"
                f"基準現價：{current_saved_report['price']} 元\n"
                f"{'='*45}\n"
                f"{current_saved_report['content']}\n"
            )
            st.download_button(
                label=f"💾 下載【{display_name}】決策報告 (.txt 永久保存)",
                data=single_txt,
                file_name=f"AI決策報告_{display_name}_{current_saved_report['timestamp'][:10]}.txt",
                mime="text/plain",
                key=f"dl_ai_{display_name}"
            )

        # 4. 集中調閱面板：查看所有曾經產出過的歷史報告
        archive_dict = st.session_state.get("ai_reports_archive", {})
        if archive_dict:
            st.markdown(f"**📚 歷史 AI 決策檔案庫（目前已儲存 {len(archive_dict)} 檔標的報告）**")
        if archive_dict:
                all_reports_txt = "【🐎 黑馬雷達 AI 戰略官 - 歷史決策總覽】\n\n"
            
                # 依時間由新到舊排序顯示
                sorted_items = sorted(archive_dict.values(), key=lambda x: x.get("timestamp", ""), reverse=True)
                for item in sorted_items:
                    st.markdown(f"#### 📌 {item['stock']} （基準價：{item['price']} 元｜時間：{item['timestamp']}）")
                    st.write(item["content"])
                    st.divider()
                    all_reports_txt += (
                        f"📌 標的：{item['stock']} | 基準價：{item['price']} 元 | 時間：{item['timestamp']}\n"
                        f"{item['content']}\n"
                        f"{'-'*50}\n\n"
                    )
            
                col_arc1, col_arc2 = st.columns(2)
                with col_arc1:
                    st.download_button(
                        label="📥 一鍵打包下載全部歷史報告 (.txt)",
                        data=all_reports_txt,
                        file_name=f"黑馬AI決策總覽_{now_tw().strftime('%Y%m%d')}.txt",
                        mime="text/plain",
                        use_container_width=True
                    )
                with col_arc2:
                    if st.button("🗑️ 清空歷史決策檔案庫", use_container_width=True):
                        st.session_state["ai_reports_archive"] = {}
                        if os.path.exists(AI_HISTORY_FILE):
                            try:
                                os.remove(AI_HISTORY_FILE)
                            except Exception:
                                pass
                    st.rerun()
    # ==============================================================================
    # 🌟 【第 4 層：底部戰情推播控制台】
    # ==============================================================================
    st.divider()
    with st.expander("戰情推播控制台｜手動測試／全體掃描", expanded=False):

        col_test_btn, col_scan_btn = st.columns(2)

        with col_test_btn:
          if st.button(
              "🔗 發送 Discord 測試訊息",
              use_container_width=True,
              help="手動測試網頁與您的 Discord 頻道是否成功對接。",
          ):
            test_time = now_tw().strftime("%Y-%m-%d %H:%M:%S")
            test_embed = {
                "title": "✅ 秉諺的黑馬雷達連線測試",
                "description": "網頁主端控制台發送成功！手動推播管道運作良好。",
                "color": 3447003,
                "footer": {"text": f"測試時間: {test_time}"},
            }
            success, msg = send_discord_webhook(DEFAULT_DISCORD_WEBHOOK, test_embed)
            if success:
              st.success("✅ " + msg)
            else:
              st.error("❌ " + msg)
        with col_scan_btn:
            if st.button("🔍 執行全體雷達大掃描", use_container_width=True, help="立即對您自選清單裡的所有股票進行技術、籌碼與跨年毛利訊號的全面掃描。"):
                with st.spinner("🚀 雷達深度掃描與毛利趨勢運算中..."):
                    daily_candidates = []
                    current_scan_dict = load_stock_dict()
                    for sid, sname in current_scan_dict.items():
                        res = run_single_scan_signal(sid, sname, DEFAULT_DISCORD_WEBHOOK)
                        if isinstance(res, dict) and 'score' in res:
                            daily_candidates.append(res)
                        time.sleep(0.2)
                
                    if daily_candidates:
                        # P1-6：陷阱不佔 Top3 買訊名額，另走警示推播
                        buy_candidates, trap_candidates = split_candidates(daily_candidates)
                        daily_candidates = buy_candidates + trap_candidates

                        for stock in daily_candidates:
                            log_signal_to_csv(stock['sid'], stock['sname'], stock['current_price'], stock['embed'])

                        top_targets = select_top_buy_candidates(daily_candidates)
                        push_ok = 0
                        push_fail = []
                        for stock in top_targets + trap_candidates:
                            ok, msg = send_discord_webhook(DEFAULT_DISCORD_WEBHOOK, stock['embed'])
                            if ok:
                                push_ok += 1
                            else:
                                push_fail.append(f"{stock['sname']}（{msg}）")
                            time.sleep(0.5)

                        st.success(f"🎉 掃描完成！共偵測到 {len(daily_candidates)} 檔訊號，達標精華 Top {len(top_targets)}、出貨陷阱警示 {len(trap_candidates)} 檔，Discord 實際推播成功 {push_ok} 則。")
                        if push_fail:
                            st.error("❌ 以下推播失敗（未假裝成功，請檢查 webhook 後重試）：" + "、".join(push_fail))
                        if trap_candidates:
                            st.warning("💀 出貨陷阱警示：" + "、".join(
                                f"{s['sname']} ({s['sid']})" for s in trap_candidates))
                        if push_ok:
                            st.toast(f"✅ 成功推送 {push_ok} 則至 Discord！", icon="🚀")
                        st.balloons()
                        time.sleep(2.5)
                        st.rerun()
                    else:
                        st.info("💡 目前所有標的指標平穩，未達警報標準。")
                        st.toast("💤 掃描完畢，目前無異常訊號。", icon="☕")

else:
    st.error("❌ 暫時無法加載技術數據，請確認標的代號。")
