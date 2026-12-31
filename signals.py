# -*- coding: utf-8 -*-
"""五大訊號 + 金星共振的共用判定邏輯（修 P0-6、P1-3、P1-4）。

app.py（網頁掃描）與 auto_scan.py（背景掃描）共用同一份判定，
避免兩邊邏輯漂移。本模組不依賴 Streamlit，可獨立單元測試。

訊號優先序（主訊號由高到低，P1-4 文件化）：
  1. 出貨陷阱（警示）— 最高優先，任何買訊都不能覆寫它（P0-6）
  2. 多指標共振金星
  3. 深水區潛龍
  4. 強勢突破
  5. 大戶惜售
  6. 低檔底背離

判定方式：先收集「所有」符合的訊號，再依上表選主訊號；
次要訊號會列在 status_msg 後段（顯示/推播可見）。
CSV 仍只記主訊號所在的整段 status_msg（格式本批不改，
回測多標籤分組留待回測批次處理）。

語意修正：
- P0-6：陷阱條件（量比 >= 1.15 且倒貨）成立即判出貨陷阱警示，
  不再要求「無金星」；同時有金星只作附加註記，
  絕不改判強勢突破/金星買訊。
- P1-3：強勢突破除量比 >= 1.15、未倒貨、大盤 allow_breakout 外，
  另加價格條件：收盤 > 20MA 且收盤 > 昨收，爆量下跌不算突破。
"""

SIGNAL_PRIORITY = {
    "trap": 1,
    "star": 2,
    "dragon": 3,
    "breakout": 4,
    "hoard": 5,
    "divergence": 6,
}

TRAP_MSG = "💀【出貨陷阱】爆量但主力高檔倒貨！"
BREAKOUT_MSG = "🚨【強勢突破】量能爆發且籌碼健康！"
HOARD_MSG = "💎【大戶惜售】量縮鎖碼，籌碼穩定"
DIVERGENCE_MSG = "🔥【低檔底背離】下跌力道竭盡，醞釀強彈！"
NEUTRAL_MSG = "⚖️ 區間溫和"

COLORS = {
    "trap": 7368816,
    "star": 16766720,
    "dragon": 16766720,
    "breakout": 16711680,
    "hoard": 3447003,
    "divergence": 16744192,
}


def _is_number(x):
    try:
        return x is not None and float(x) == float(x)
    except (TypeError, ValueError):
        return False


def detect_dragon_support(df, current_price, today_volume, rsi,
                          chip_dumping, inst_val):
    """深水區潛龍條件（沿用舊邏輯）：回傳支撐類型字串或 None。"""
    try:
        last = df.iloc[-1]
        ma60, ma240 = last.get("MA60", 0), last.get("MA240", 0)
        vol_ma20 = df["Volume"].rolling(20).mean().iloc[-1]
        if not (_is_number(ma60) and _is_number(ma240)
                and _is_number(vol_ma20)):
            return None
        if ma60 <= 0 or ma240 <= 0:
            return None
        is_near_ma60 = abs(current_price - ma60) / ma60 <= 0.06
        is_near_ma240 = abs(current_price - ma240) / ma240 <= 0.06
        if (
            (is_near_ma60 or is_near_ma240)
            and (today_volume < vol_ma20 * 0.5)
            and (rsi <= 35)
            and not chip_dumping
            and vol_ma20 > 250
            and inst_val > 1.0
        ):
            return "年線(240MA)" if is_near_ma240 else "季線(60MA)"
    except Exception:
        return None
    return None


def detect_divergence(df, current_price, rsi, chip_dumping):
    """低檔底背離條件（沿用舊邏輯）：價格創 10 日新低但 RSI 未創新低。"""
    try:
        if len(df) < 10 or chip_dumping:
            return False
        past_min_close = df.iloc[-10:-1]["Close"].min()
        past_min_rsi = df.iloc[-10:-1]["RSI"].min()
        return bool(
            (current_price <= past_min_close)
            and (rsi > past_min_rsi)
            and (rsi < 40)
        )
    except Exception:
        return False


def collect_signals(*, vol_ratio, chip_dumping, allow_breakout,
                    current_price, prev_close, ma20, ma5, rsi, inst_val,
                    has_star, star_msg, dragon_support=None,
                    divergence=False):
    """收集所有符合的訊號，回傳依優先序排序的清單。

    每筆為 {"key", "msg", "color"}。陷阱與突破互斥（倒貨與否決定），
    其餘訊號可同時成立，全部保留供主/次要標示。
    """
    found = []

    # P0-6：陷阱不再要求無金星；金星不能取消陷阱
    if vol_ratio >= 1.15 and chip_dumping:
        found.append({"key": "trap", "msg": TRAP_MSG,
                      "color": COLORS["trap"]})
    # P1-3：突破加價格條件（收盤 > 20MA 且 > 昨收）
    elif (
        vol_ratio >= 1.15
        and not chip_dumping
        and allow_breakout
        and _is_number(ma20) and ma20 > 0
        and current_price > ma20
        and _is_number(prev_close) and prev_close > 0
        and current_price > prev_close
    ):
        found.append({"key": "breakout", "msg": BREAKOUT_MSG,
                      "color": COLORS["breakout"]})

    if vol_ratio < 0.7 and _is_number(ma5) \
            and current_price >= ma5 and (rsi >= 50 or inst_val > 15):
        found.append({"key": "hoard", "msg": HOARD_MSG,
                      "color": COLORS["hoard"]})

    if dragon_support:
        found.append({
            "key": "dragon",
            "msg": f"🐉【深水區潛龍】測 {dragon_support} (籌碼安全)！",
            "color": COLORS["dragon"],
        })

    if divergence:
        found.append({"key": "divergence", "msg": DIVERGENCE_MSG,
                      "color": COLORS["divergence"]})

    if has_star:
        found.append({"key": "star", "msg": star_msg,
                      "color": COLORS["star"]})

    found.sort(key=lambda s: SIGNAL_PRIORITY[s["key"]])
    return found


def decide_signal(**kwargs):
    """依優先序選主訊號，組出 status_msg。

    回傳 dict：triggered / primary / secondary / status_msg /
    color_hex（無訊號時 None）/ is_trap / has_star。
    """
    found = collect_signals(**kwargs)
    if not found:
        return {
            "triggered": False,
            "primary": None,
            "secondary": [],
            "status_msg": NEUTRAL_MSG,
            "color_hex": None,
            "is_trap": False,
            "has_star": bool(kwargs.get("has_star")),
        }

    primary, secondary = found[0], found[1:]
    status_msg = primary["msg"]
    if secondary:
        status_msg += "（同時符合：" + "、".join(
            s["msg"] for s in secondary) + "）"
    if primary["key"] == "trap" and any(
            s["key"] == "star" for s in secondary):
        status_msg += " ⚠️ 另有金星共振，仍以出貨警示為準，切勿追價！"

    return {
        "triggered": True,
        "primary": primary,
        "secondary": secondary,
        "status_msg": status_msg,
        "color_hex": primary["color"],
        "is_trap": primary["key"] == "trap",
        "has_star": bool(kwargs.get("has_star")),
    }


def is_trap_candidate(candidate):
    """候選 dict 是否為出貨陷阱警示（優先看 is_trap 欄位）。"""
    if candidate.get("is_trap"):
        return True
    primary = candidate.get("primary_key")
    if primary:
        return primary == "trap"
    return "出貨陷阱" in str(candidate.get("status_msg", ""))


def split_candidates(candidates):
    """把候選分成 (買訊候選, 陷阱警示候選)，各自依分數由高到低。"""
    buys = [c for c in candidates if not is_trap_candidate(c)]
    traps = [c for c in candidates if is_trap_candidate(c)]
    buys.sort(key=lambda x: x.get("score", 0), reverse=True)
    traps.sort(key=lambda x: x.get("score", 0), reverse=True)
    return buys, traps


def select_top_buy_candidates(candidates, limit=3, min_score=25.0):
    """Top N 買訊推播名單：陷阱不參與競爭、不佔名額（P1-6）。"""
    buys, _ = split_candidates(candidates)
    return [c for c in buys if c.get("score", 0) >= min_score][:limit]


def is_vip_push_signal(candidate):
    """自選股 VIP 推播資格訊號：金星／潛龍／底背離，陷阱不走此通道。"""
    if is_trap_candidate(candidate) or not candidate.get("is_vip"):
        return False
    msg = str(candidate.get("status_msg", ""))
    return bool(candidate.get("has_star")) or "潛龍" in msg or "底背離" in msg


def select_vip_push_candidates(candidates, limit=3):
    """自選股 VIP 只推分數前 3 名，避免一次通知太多；紀錄不受影響。"""
    vip = [c for c in candidates if is_vip_push_signal(c)]
    vip.sort(key=lambda x: x.get("score", 0), reverse=True)
    return vip[:limit]


# ---------------------------------------------------------------------------
# ⭐ 多指標共振金星：live（app/auto）與回測共用同一份定義（修 P1-9）。
# 嚴格零未來函數：near 只看當日與前一日金叉，禁止 shift(-1)；
# 「昨日金星確認」= 前一日 bull_res 成立且今日收盤守穩前一日低點。
# df 需含 DIF/DEA/K/D/Open/Close/Volume/Vol_MA5/MACD_Hist 欄位。
# ---------------------------------------------------------------------------
def golden_star_series(df):
    """回傳每根 K 是否亮起金星共振的布林 Series（落點為確認日）。"""
    macd_gold = (df["DIF"] > df["DEA"]) & (df["DIF"].shift(1) <= df["DEA"].shift(1))
    kd_gold = (df["K"] > df["D"]) & (df["K"].shift(1) <= df["D"].shift(1))
    vol_burst = (df["Close"] > df["Open"]) & (df["Volume"] >= df["Vol_MA5"] * 1.15)
    macd_gold_near = macd_gold | macd_gold.shift(1, fill_value=False)
    kd_gold_near = kd_gold | kd_gold.shift(1, fill_value=False)
    return (
        kd_gold
        & (macd_gold_near | (vol_burst & (df["MACD_Hist"] > df["MACD_Hist"].shift(1))))
    ) | (macd_gold & kd_gold_near)


def check_bull_resonance_signal(df_scan):
    """檢查最新一日或前一日是否剛亮起金星（app/auto 共用）。"""
    if df_scan is None or len(df_scan) < 5:
        return False, ""
    bull_res = golden_star_series(df_scan)
    if bool(bull_res.iloc[-1]):
        return True, "⭐【多指標共振】今日 KD+MACD 同步轉強買點！"
    if (
        len(bull_res) >= 2
        and bool(bull_res.iloc[-2])
        and float(df_scan["Close"].iloc[-1]) >= float(df_scan["Low"].iloc[-2])
    ):
        return True, "⭐【多指標共振】昨日金星確認＋今日守穩續攻！"
    return False, ""


# ==============================================================================
# 量能流向（修 P1-2：原「三大法人籌碼」代理值正規化並改名）
# 近 N 日「漲日量 - 跌日量」除以同期總量，得到 -1~1 的流向比，
# 大小股同型態同分，不再用絕對張數門檻。這不是法人買賣超，
# 顯示名稱一律用「量能流向」，不得宣稱三大法人/主力進出。
# ==============================================================================
FLOW_STRONG_RATIO = 0.3    # |流向比| >= 0.3 視為強流入/強流出（倒貨）
FLOW_SCORE_FULL_RATIO = 0.6  # 流向比達 0.6 時量能流向分滿分 100


def volume_flow(df, days=5):
    """回傳 dict：ratio（-1~1）、net（淨量能差，張）、
    is_outflow / is_inflow、status（顯示文字）。資料不足 ratio=0。"""
    result = {"ratio": 0.0, "net": 0.0, "is_outflow": False,
              "is_inflow": False, "status": "⚖️ 量能流向溫和"}
    if df is None or len(df) < days + 1:
        return result
    try:
        closes = [float(c) for c in df["Close"].tail(days + 1)]
        vols = [float(v) for v in df["Volume"].tail(days)]
    except Exception:
        return result
    net = 0.0
    total = 0.0
    for i, vol in enumerate(vols):
        diff = closes[i + 1] - closes[i]
        if diff > 0:
            net += vol
        elif diff < 0:
            net -= vol
        total += abs(vol)
    ratio = net / total if total > 0 else 0.0
    result["ratio"] = round(ratio, 4)
    result["net"] = round(net, 1)
    result["is_outflow"] = ratio <= -FLOW_STRONG_RATIO
    result["is_inflow"] = ratio >= FLOW_STRONG_RATIO
    pct = f"{ratio * 100:+.0f}%"
    if result["is_inflow"]:
        result["status"] = f"🚀 **量能強流入（流向比 {pct}）**"
    elif result["is_outflow"]:
        result["status"] = f"⚠️ __**量能強流出・倒貨型態（流向比 {pct}）**__"
    else:
        result["status"] = f"⚖️ 量能流向溫和（流向比 {pct}）"
    return result


def flow_score(ratio):
    """流向比 -> 0~100 分（權重由呼叫端維持 50% 不變）。"""
    if ratio is None:
        ratio = 0.0
    return min(max((float(ratio) / FLOW_SCORE_FULL_RATIO) * 100, 0), 100)


# --- 葛蘭碧八條（第九批補完①⑤⑥⑦；附加標註，不影響主訊號/評分/Top3）---
GRANVILLE_RULES = [
    ("G1_BUY", "①", "買進", "均線止跌轉平，股價向上突破 20MA"),
    ("G2_BUY", "②", "買進", "回檔 20MA 獲支撐"),
    ("G3_BUY", "③", "買進", "短暫跌破 20MA 後迅速站回"),
    ("G4_REBOUND", "④", "買進", "負乖離過大，超跌反彈觀察"),
    ("G5_SELL", "⑤", "賣出", "均線仍上揚，股價跌破 20MA"),
    ("G6_SELL", "⑥", "賣出", "均線下彎，反彈至 20MA 附近受阻"),
    ("G7_SELL", "⑦", "賣出", "均線下彎，短暫站上後又跌回 20MA 下"),
    ("G8_WARN", "⑧", "警示", "正乖離過大，超漲防回檔"),
]


def detect_granville_signals(df_kline):
    """葛蘭碧八條判定（儀表板顯示＋掃描附加標註共用）。

    回傳 list[dict]：code/num/category/badge/detail/color。
    ②③④⑧定義與原 app.py 版一致；①⑤⑥⑦為第九批補齊。
    本函式只做標註，不參與主訊號優先序、評分或 Top3。
    """
    out = []
    if df_kline is None or len(df_kline) < 25:
        return out
    try:
        df = df_kline.copy()
        if "MA20" not in df.columns:
            df["MA20"] = df["Close"].rolling(window=20).mean()
        today, yesterday = df.iloc[-1], df.iloc[-2]
        curr_close, curr_open = float(today["Close"]), float(today["Open"])
        curr_ma20, prev_ma20 = float(today["MA20"]), float(yesterday["MA20"])
        prev_close = float(yesterday["Close"])
        if curr_ma20 <= 0 or prev_ma20 <= 0:
            return out
        ma5_ago = float(df["MA20"].iloc[-6])
    except Exception:
        return out
    bias_20 = (curr_close - curr_ma20) / curr_ma20 * 100
    ma_rising = curr_ma20 >= prev_ma20 * 0.999
    ma_falling = curr_ma20 < prev_ma20 * 0.999
    try:
        vol_ma20 = float(df["Volume"].rolling(20).mean().iloc[-1])
        vol_contracted = float(today["Volume"]) < vol_ma20 * 0.85
    except Exception:
        vol_contracted = False

    def add(code, badge, detail, color):
        meta = {r[0]: r for r in GRANVILLE_RULES}[code]
        out.append({"code": code, "num": meta[1], "category": meta[2],
                    "badge": badge, "detail": detail, "color": color})

    # ① 均線由跌轉平/上揚（5 日前 MA 高於昨日、今日止跌），股價突破 MA
    if (prev_close <= prev_ma20 and curr_close > curr_ma20 and ma_rising
            and ma5_ago > prev_ma20 and curr_close > curr_open):
        add("G1_BUY", "🟢 葛蘭碧 ① 號：均線止跌突破",
            f"20MA 下跌後止跌走平，股價向上突破月線（乖離率 {bias_20:.1f}%），趨勢反轉買點。", "#00E676")
    # ② 原定義
    if ma_rising and curr_close >= curr_ma20 and -0.5 <= bias_20 <= 2.0:
        add("G2_BUY", "🟢 葛蘭碧 ② 號：回檔月線支撐",
            f"股價拉回 20MA (乖離率 {bias_20:.1f}%) 止跌守穩，均線上揚具備助漲力道。"
            + ("（符合量縮惜售特性）" if vol_contracted else ""), "#00E676")
    # ③ 原定義（排除①已涵蓋的均線止跌情境，避免重複標註）
    if (prev_close < prev_ma20 and curr_close > curr_ma20 and curr_close > curr_open
            and not any(s["code"] == "G1_BUY" for s in out)):
        add("G3_BUY", "⚡ 葛蘭碧 ③ 號：假跌破強勢站回",
            "短暫摜破 20MA 後今日迅速收復失土，主力洗盤完成，維持偏多格局。", "#FFD600")
    # ④ 原定義
    if bias_20 <= -12.0:
        add("G4_REBOUND", "❄️ 葛蘭碧 ④ 號：月線負乖離超跌",
            f"20MA 負乖離達 {bias_20:.1f}%，短線恐慌殺盤過度，留意技術性反彈機會。", "#00B0FF")
    # ⑤ 均線仍上揚/走平，股價跌破 MA
    if prev_close >= prev_ma20 and curr_close < curr_ma20 and ma_rising:
        add("G5_SELL", "🔴 葛蘭碧 ⑤ 號：跌破上揚月線",
            f"股價跌破仍上揚的 20MA（乖離率 {bias_20:.1f}%），多頭結構轉弱，留意減碼。", "#FF5252")
    # ⑥ 均線下彎，反彈至 MA 附近（乖離 -2%~0）仍收在 MA 下
    if ma_falling and curr_close < curr_ma20 and -2.0 <= bias_20 < 0:
        add("G6_SELL", "🔴 葛蘭碧 ⑥ 號：反彈月線受阻",
            f"20MA 下彎中，股價反彈至月線附近（乖離率 {bias_20:.1f}%）仍無法站上，壓力未解。", "#FF5252")
    # ⑦ 均線下彎，昨日短暫站上、今日跌回 MA 下
    if ma_falling and prev_close > prev_ma20 and curr_close < curr_ma20:
        add("G7_SELL", "🔴 葛蘭碧 ⑦ 號：站上月線又跌回",
            f"20MA 下彎中短暫站上後又跌回月線下（乖離率 {bias_20:.1f}%），假突破，空方格局未改。", "#FF5252")
    # ⑧ 原定義
    if bias_20 >= 12.0:
        add("G8_WARN", "⚠️ 葛蘭碧 ⑧ 號：月線正乖離超漲",
            f"目前 20MA 正乖離達 {bias_20:.1f}%，短線過熱，切忌盲目追高，謹防拉回修正。", "#FF9100")
    return out


def granville_annotation(df_kline):
    """掃描附加標註文字，如「同時符合葛蘭碧②⑧」；無觸發回空字串。"""
    hits = detect_granville_signals(df_kline)
    if not hits:
        return ""
    return "同時符合葛蘭碧" + "".join(s["num"] for s in hits)


def _recent_breakout_volume(closes, vols, neckline, after_idx=0, days=30):
    """型態完成後曾帶量（量比 >= 1.15）收上頸線，且其後未跌回。

    突破確立不只看今日量：突破後停留在頸線上方、量能回正常，
    不應翻回蓄勢（W底與圓弧底共用同一口徑）。量能日須在型態
    完成（after_idx）之後，型態前的帶量高價日不算；帶量假突破
    後跌回頸線下、再無量站回，也不算確立。
    """
    for i in range(max(5, after_idx, len(closes) - days), len(closes)):
        base = sum(vols[i - 5:i]) / 5
        if (closes[i] > neckline and base > 0 and vols[i] >= base * 1.15
                and all(c > neckline * 0.995 for c in closes[i:])):
            return True
    return False


# ==============================================================================
# 型態白話方向（純顯示）：偏漲/偏跌只是傾向，偏漲≠一定漲、偏跌≠一定跌，
# 未突破/跌破關鍵邊界前不進場。旗形/楔形/對稱三角形尚未實作，不在此表。
PATTERN_PLAIN_DIRECTION = {
    "W_BOTTOM": "偏漲（跌深打底，等帶量站上頸線才算確認）",
    "M_TOP": "偏跌（漲高做頭，怕跌破頸線）",
    "ROUNDED_BOTTOM": "偏漲（低檔慢慢打底，等帶量站上頸線才算確認）",
    "ROUNDED_TOP": "偏跌（高檔慢慢做頭，怕跌破頸線）",
    "BOX": "方向未定（突破上緣偏漲、跌破下緣偏跌）",
    "ASC_TRIANGLE": "偏漲（低點一直墊高，等突破上緣）",
    "DESC_TRIANGLE": "偏跌（高點一直降低，怕跌破下緣）",
}


# 📐 型態反轉偵測：雙重頂 (M頂) / 雙重底 (W底)（純顯示輔助，非買賣訊號）
# ==============================================================================
def _dp_pivots(values, kind):
    """局部轉折點（前後各 2 根）；平台相鄰轉折合併，只留最極端一個。"""
    raw = []
    for i in range(2, len(values) - 2):
        window = values[i - 2:i + 3]
        if kind == "peak" and values[i] >= max(window):
            raw.append((i, float(values[i])))
        if kind == "trough" and values[i] <= min(window):
            raw.append((i, float(values[i])))
    merged = []
    for idx, val in raw:
        if merged and idx - merged[-1][0] <= 3:
            prev_idx, prev_val = merged[-1]
            better = val > prev_val if kind == "peak" else val < prev_val
            if better:
                merged[-1] = (idx, val)
        else:
            merged.append((idx, val))
    return merged


def detect_double_patterns(df_kline, lookback=60, tolerance=0.035, min_trend_pct=0.08):
    """偵測 W底 / M頂，回傳 list[dict]（可能同時有兩種型態）。

    純顯示輔助：不參與主訊號、評分、Top3、推播或回測。
    修正 Gemini 原案：平台轉折去重、掃描候選配對（非只取最後兩個）、
    W底驗前段跌勢、M頂驗前段漲勢、第二底/頂量縮註記、
    頸線突破/跌破量能分級、W 與 M 同時成立都回傳不互相蓋掉。
    本模組維持零 import，純 python 實作。
    """
    if df_kline is None or len(df_kline) < 40:
        return []
    try:
        sub = df_kline.tail(lookback)
        highs = [float(x) for x in sub["High"].tolist()]
        lows = [float(x) for x in sub["Low"].tolist()]
        closes = [float(x) for x in sub["Close"].tolist()]
        vols = [float(x) for x in sub["Volume"].tolist()]
    except Exception:
        return []
    n = len(closes)
    if n < 40 or closes[-1] <= 0:
        return []
    curr_close = closes[-1]
    prev5 = vols[-6:-1]
    vol_base = sum(prev5) / len(prev5) if prev5 else 0
    vol_ratio = round(vols[-1] / vol_base, 2) if vol_base > 0 else 1.0
    is_vol_burst = vol_ratio >= 1.15

    def vol_around(idx):
        seg = vols[max(0, idx - 1):idx + 2]
        return sum(seg) / len(seg) if seg else 0

    results = []

    # ---- W底 ----
    troughs = _dp_pivots(lows, "trough")
    best_w = None
    for a in range(len(troughs)):
        for b in range(a + 1, len(troughs)):
            (i1, v1), (i2, v2) = troughs[a], troughs[b]
            if i1 < 5 or i2 - i1 < 5 or n - 1 - i2 > 25:
                continue
            if abs(v1 - v2) / max(v1, 1e-6) > tolerance:
                continue
            neckline = max(highs[i1:i2 + 1])
            base_low = min(v1, v2)
            height = neckline - base_low
            if height / max(base_low, 1e-6) < 0.03:
                continue
            # 前段跌勢（嚴格濾網）：底①前 20 日最高到低點跌幅 >= 8%
            prior_high = max(highs[max(0, i1 - 20):i1 + 1])
            if (prior_high - v1) / max(prior_high, 1e-6) < min_trend_pct:
                continue
            if not (neckline * 0.97 <= curr_close <= neckline * 1.08):
                continue
            if vol_around(i2) >= vol_around(i1):  # 第二底 3 日均量須小於第一底
                continue
            score = i2 + height / max(base_low, 1e-6) * 100
            if best_w is None or score > best_w[0]:
                best_w = (score, i1, v1, i2, v2, neckline, height)
    if best_w:
        _, i1, v1, i2, v2, neckline, height = best_w
        target = round(neckline + height, 2)
        neck_r = round(neckline, 2)
        confirmed = curr_close > neckline and _recent_breakout_volume(closes, vols, neckline, after_idx=i2)
        shrink_note = "第二底量縮，賣壓衰竭"
        if confirmed:
            badge, color, status = "🔥 雙重底 (W底) 突破確立", "#00E676", "CONFIRMED"
            vol_note = f"近 30 日曾帶量站上頸線（今日量比 {vol_ratio}x），確認度較高"
        else:
            badge, color, status = "👀 雙重底 (W底) 蓄勢挑戰頸線", "#38BDF8", "FORMING"
            vol_note = (f"已站上頸線但量比 {vol_ratio}x 未達 1.15，無量突破只算蓄勢，留意假突破"
                        if curr_close > neckline else
                        f"目前量比 {vol_ratio}x（待帶量突破 {neck_r} 元確認）")
        results.append({
            "type": "W_BOTTOM", "status": status, "badge": badge, "color": color,
            "direction": PATTERN_PLAIN_DIRECTION["W_BOTTOM"],
            "neckline": neck_r, "target": target,
            "p1": round(v1, 2), "p2": round(v2, 2), "vol_ratio": vol_ratio,
            "vol_note": f"{vol_note}；{shrink_note}",
            "detail": (f"底① {round(v1, 2)} 元 / 底② {round(v2, 2)} 元，前段跌勢成立，"
                       + (f"已站上頸線 {neck_r} 元，等距目標價上看 {target} 元。"
                          if confirmed else
                          f"逼近頸線壓力 {neck_r} 元，有效突破後等距目標 {target} 元。")),
            "_dist": abs(curr_close - neckline) / neckline,
        })

    # ---- M頂 ----
    peaks = _dp_pivots(highs, "peak")
    best_m = None
    for a in range(len(peaks)):
        for b in range(a + 1, len(peaks)):
            (i1, v1), (i2, v2) = peaks[a], peaks[b]
            if i1 < 5 or i2 - i1 < 5 or n - 1 - i2 > 25:
                continue
            if abs(v1 - v2) / max(v1, 1e-6) > tolerance:
                continue
            neckline = min(lows[i1:i2 + 1])
            top_high = max(v1, v2)
            height = top_high - neckline
            if height / max(neckline, 1e-6) < 0.03:
                continue
            # 前段漲勢（嚴格濾網）：頂①前 20 日最低到高點漲幅 >= 8%
            prior_low = min(lows[max(0, i1 - 20):i1 + 1])
            if (v1 - prior_low) / max(prior_low, 1e-6) < min_trend_pct:
                continue
            if not (neckline * 0.92 <= curr_close <= neckline * 1.03):
                continue
            if vol_around(i2) >= vol_around(i1):  # 第二頂 3 日均量須小於第一頂
                continue
            score = i2 + height / max(neckline, 1e-6) * 100
            if best_m is None or score > best_m[0]:
                best_m = (score, i1, v1, i2, v2, neckline, height)
    if best_m:
        _, i1, v1, i2, v2, neckline, height = best_m
        target = round(max(neckline - height, 0.01), 2)
        neck_r = round(neckline, 2)
        confirmed = curr_close < neckline
        shrink_note = "第二頂量縮，追價力道衰竭"
        if confirmed:
            badge, color, status = "⚠️ 雙重頂 (M頂) 跌破頸線警示", "#EF4444", "CONFIRMED"
            vol_note = (f"跌破放量（量比 {vol_ratio}x，賣壓沉重）" if is_vol_burst
                        else f"目前量比 {vol_ratio}x（觀察是否迅速站回）")
        else:
            badge, color, status = "🟠 雙重頂 (M頂) 回測頸線警戒", "#F59E0B", "FORMING"
            vol_note = f"目前量比 {vol_ratio}x（緊盯 {neck_r} 元支撐防守）"
        results.append({
            "type": "M_TOP", "status": status, "badge": badge, "color": color,
            "direction": PATTERN_PLAIN_DIRECTION["M_TOP"],
            "neckline": neck_r, "target": target,
            "p1": round(v1, 2), "p2": round(v2, 2), "vol_ratio": vol_ratio,
            "vol_note": f"{vol_note}；{shrink_note}",
            "detail": (f"頂① {round(v1, 2)} 元 / 頂② {round(v2, 2)} 元，前段漲勢成立，"
                       + (f"已跌破頸線 {neck_r} 元，等距下跌測幅約 {target} 元。"
                          if confirmed else
                          f"回測頸線支撐 {neck_r} 元，若有效跌破測幅下看 {target} 元。")),
            "_dist": abs(curr_close - neckline) / neckline,
        })

    # 已確認優先，其次距頸線較近者；兩種型態都保留不互相蓋掉
    results.sort(key=lambda r: (0 if r["status"] == "CONFIRMED" else 1, r["_dist"]))
    for r in results:
        r.pop("_dist", None)
    return results


def detect_double_pattern(df_kline, lookback=60, tolerance=0.035):
    """相容單一回傳：取最優先型態，無型態回 None。"""
    hits = detect_double_patterns(df_kline, lookback=lookback, tolerance=tolerance)
    return hits[0] if hits else None


# ==============================================================================
# 🥣 型態反轉偵測：圓弧頂 (碗形頂) / 圓弧底 (碗形底)（純顯示輔助，非買賣訊號）
# ==============================================================================
def detect_rounded_patterns(df_kline, lookback=120, min_depth_pct=0.06,
                            min_trend_pct=0.08):
    """偵測圓弧底 / 圓弧頂，回傳 list[dict]（可能同時有兩種型態）。

    純顯示輔助：不參與主訊號、評分、Top3、推播或回測。
    嚴格濾網（取教材確認重點中的型態完整、收盤突破、成交量三項）：
    弧長 >= 30 根、前段趨勢（前段起點段均價到左緣）>= 8%、弧深 >= 6%、左右兩半分段均價單調
    漸進（非急 V）、弧內逆向反彈 <= 弧深 35%（擋 W底/M頂 的中間峰谷）、
    弧中點明顯低於弦線（曲率驗證，擋線性 V 形）、中心量縮於左緣、
    現價須在頸線附近；圓弧底近 30 日曾帶量（量比 >= 1.15）站上頸線且未跌回頸線下 0.5% 以上才算確立，
    圓弧頂跌破頸線警示（量能只註記不硬擋，與 M頂 一致）。
    本模組維持零 import，純 python 實作。
    """
    if df_kline is None or len(df_kline) < 60:
        return []
    try:
        sub = df_kline.tail(lookback)
        closes = [float(x) for x in sub["Close"].tolist()]
        vols = [float(x) for x in sub["Volume"].tolist()]
    except Exception:
        return []
    n = len(closes)
    if n < 60 or closes[-1] <= 0:
        return []
    curr_close = closes[-1]
    prev5 = vols[-6:-1]
    vol_base = sum(prev5) / len(prev5) if prev5 else 0
    vol_ratio = round(vols[-1] / vol_base, 2) if vol_base > 0 else 1.0
    is_vol_burst = vol_ratio >= 1.15

    # 5 日置中平滑，降噪但不位移弧底/弧頂位置
    smooth = []
    for i in range(n):
        seg = closes[max(0, i - 2):i + 3]
        smooth.append(sum(seg) / len(seg))

    def seg_avg(vals, lo, hi):  # [lo, hi) 平均
        seg = vals[lo:hi]
        return sum(seg) / len(seg) if seg else 0.0

    results = []
    # z 座標統一成「碗形」：圓弧底 z=收盤；圓弧頂 z=-收盤（弧頂變弧底）
    for is_bottom in (True, False):
        z = smooth if is_bottom else [-c for c in smooth]
        candidates = []
        for b in range(n - 21, n):  # 右緣須在最近 20 根內，型態還新鮮
            for a in range(20, b - 29):  # 弧長 >= 30，且左緣前須有完整 20 根前段趨勢
                rim_z = z[a]
                neckline = rim_z if is_bottom else -rim_z
                if neckline <= 0:
                    continue
                # 現價與右緣價都須在頸線附近（同雙重型態的距離門檻）
                for m in range(a + 12, b - 11):
                    frac = (m - a) / (b - a)
                    if not (0.35 <= frac <= 0.65):
                        continue
                    trough_z = z[m]
                    depth = rim_z - trough_z
                    if depth / neckline < min_depth_pct:
                        continue
                    if trough_z > min(z[a:b + 1]) + 0.01 * depth:
                        continue  # 弧心須是整段最低（z 座標）
                    # 左右緣對稱：右緣平滑價須回到左緣頸線附近（±5%）
                    if abs(z[b] - rim_z) / neckline > 0.05:
                        continue
                    # 左緣錨定：進弧斜率不可已明顯放緩（放緩是弧內特徵），
                    # 避免把弧內斜坡誤認左緣、生出假頸線
                    if a >= 10:
                        slope_before = (z[a] - z[a - 10]) / 10
                        slope_after = (z[a + 10] - z[a]) / 10
                        # 進弧前須是同方向趨勢（z 下降），反彈進弧不算；
                        # 斜率不可已明顯放緩（放緩是弧內特徵）
                        if slope_before >= 0 or slope_after / slope_before < 0.55:
                            continue
                    # 左緣不得比近 3 日 prior 平滑價低太多（滑進弧內
                    # 壓低頸線、灌水前段趨勢的防線）
                    if a >= 3 and rim_z < max(z[a - 3:a]) - max(0.025 * neckline, 0.18 * depth, 3.5 * abs((z[a] - z[a - 10]) / 10)):
                        continue
                    # 前段趨勢須大致單調（分段均價遞減），急跌反彈不算趨勢
                    p1 = seg_avg(z, a - 20, a - 13)
                    p2 = seg_avg(z, a - 13, a - 6)
                    p3 = seg_avg(z, a - 6, a + 1)
                    if not (p1 - p2 >= 0.015 * neckline
                            and p2 - p3 >= 0.015 * neckline):
                        continue
                    # 兩半分段均價單調漸進：左半三段遞減、右半三段遞增
                    def thirds(lo, hi):
                        step = max((hi - lo) // 3, 1)
                        return (seg_avg(z, lo, lo + step),
                                seg_avg(z, lo + step, lo + 2 * step),
                                seg_avg(z, lo + 2 * step, hi + 1))
                    l1, l2, l3 = thirds(a, m)
                    r1, r2, r3 = thirds(m, b)
                    if not (l1 - l2 >= 0.08 * depth and l2 - l3 >= 0.08 * depth):
                        continue
                    if not (r2 - r1 >= 0.08 * depth and r3 - r2 >= 0.08 * depth):
                        continue
                    # 曲率：兩半中點須明顯低於弦線（線性 V 形在此被擋）
                    mid_l = z[a + (m - a) // 2]
                    mid_r = z[m + (b - m) // 2]
                    if mid_l > (rim_z + trough_z) / 2 - 0.10 * depth:
                        continue
                    if mid_r > (trough_z + z[b]) / 2 - 0.10 * depth:
                        continue
                    # 逆向反彈上限：左半反彈、右半拉回都 <= 弧深 35%
                    run_min, max_rebound = z[a], 0.0
                    for i in range(a, m + 1):
                        run_min = min(run_min, z[i])
                        max_rebound = max(max_rebound, z[i] - run_min)
                    run_max, max_pullback = z[m], 0.0
                    for i in range(m, b + 1):
                        run_max = max(run_max, z[i])
                        max_pullback = max(max_pullback, run_max - z[i])
                    if max_rebound > 0.35 * depth or max_pullback > 0.35 * depth:
                        continue
                    # 中心量縮：弧心附近均量須小於左緣均量
                    vol_center = seg_avg(vols, max(0, m - 3), m + 4)
                    vol_left = seg_avg(vols, a, a + 7)
                    if vol_left <= 0 or vol_center >= vol_left * 0.95:
                        continue
                    # 拋物線擬合殘差：選形狀最像弧者，而非最長最深者
                    # （避免把前段趨勢也算進弧裡、頸線被拉偏）
                    sq, cnt = 0.0, 0
                    for i in range(a, b + 1, 3):
                        denom = (m - a) if i <= m else (b - m)
                        pred = trough_z + depth * ((i - m) / max(denom, 1)) ** 2
                        sq += (z[i] - pred) ** 2
                        cnt += 1
                    resid_ratio = (sq / max(cnt, 1)) ** 0.5 / depth
                    if resid_ratio > 0.15:
                        continue
                    # 前段線性擬合殘差：左緣須是趨勢段與弧的交界，
                    # 滑進弧內的候選前段含曲率、殘差明顯較大
                    seg = z[a - 20:a + 1]
                    xs = list(range(len(seg)))
                    mx = sum(xs) / len(xs)
                    my = sum(seg) / len(seg)
                    denom = sum((x - mx) ** 2 for x in xs)
                    slope = (sum((x - mx) * (y - my) for x, y in zip(xs, seg))
                             / denom) if denom else 0
                    inter = my - slope * mx
                    # 穩健殘差：剔除最大 3 個平方殘差，單根尖峰
                    # 不應把真交界評分打爛、逼出滑移假左緣
                    sq = sorted((y - (inter + slope * x)) ** 2
                                for x, y in zip(xs, seg))
                    prior_resid = (sum(sq[:-3]) / max(len(sq) - 3, 1)) ** 0.5
                    sb = (z[a] - z[a - 10]) / 10
                    sa = (z[a + 10] - z[a]) / 10
                    kink = abs(sa / sb - 1) if sb else 0
                    score = (-resid_ratio * 1000 - prior_resid / neckline * 2000
                             + (b - a) * 0.5 + kink * 30
                             - max(0, (b - a) - 60) * 2)
                    candidates.append((score, a, m, b, neckline, depth, z[b], trough_z))
        if not candidates:
            continue
        # 分數接近的候選取最早左緣：交界在趨勢段末端，
        # 不取滑進弧內、擬合略好的子弧
        top_score = max(c[0] for c in candidates)
        best = min((c for c in candidates if c[0] >= top_score - 20),
                   key=lambda c: (c[1], -c[0]))
        _, a, m, b, neckline, depth, right_z, trough_z = best
        # 交界候選定案後才驗前段趨勢與現價距離：趨勢不足或現價
        # 不在頸線附近就整體不報，不退而求其次選滑移的假左緣
        if (seg_avg(z, a - 20, a - 15) - z[a]) / neckline < min_trend_pct:
            continue
        lo_r, hi_r = (0.97, 1.10) if is_bottom else (0.90, 1.03)
        if not (lo_r <= curr_close / neckline <= hi_r):
            continue
        # 頸線取左右緣較高肩（z 座標），避免左緣滑進弧內壓低頸線
        neck_z = max(z[a], right_z) if abs(right_z - z[a]) / neckline <= 0.015 else z[a]
        neckline = neck_z if is_bottom else -neck_z
        depth = neck_z - trough_z
        neck_r = round(neckline, 2)
        arc_price = round(smooth[m], 2)
        bars = b - a
        depth_pct = round(depth / neckline * 100, 1)
        if is_bottom:
            target = round(neckline + depth, 2)
            confirmed = curr_close > neckline and _recent_breakout_volume(closes, vols, neckline, after_idx=max(b - 2, 0))
            if confirmed:
                badge, color, status = "🔥 圓弧底 (碗形底) 突破確立", "#00E676", "CONFIRMED"
                vol_note = f"近 30 日曾帶量站上頸線（今日量比 {vol_ratio}x）；弧心量縮"
            else:
                badge, color, status = "👀 圓弧底 (碗形底) 蓄勢挑戰頸線", "#38BDF8", "FORMING"
                vol_note = (f"已站上頸線但量比 {vol_ratio}x 未達 1.15，無量突破只算蓄勢，留意假突破"
                            if curr_close > neckline else
                            f"目前量比 {vol_ratio}x（待帶量突破 {neck_r} 元確認）；弧心量縮")
            detail = (f"左緣 {neck_r} 元、弧底 {arc_price} 元，{bars} 根 K 線緩跌緩升成碗形"
                      f"（弧深 {depth_pct}%），"
                      + (f"已帶量站上頸線，等距目標價上看 {target} 元。"
                         if confirmed else
                         f"逼近頸線壓力 {neck_r} 元，有效突破後等距目標 {target} 元。"))
            rtype = "ROUNDED_BOTTOM"
        else:
            target = round(max(neckline - depth, 0.01), 2)
            confirmed = curr_close < neckline
            if confirmed:
                badge, color, status = "⚠️ 圓弧頂 (碗形頂) 跌破頸線警示", "#EF4444", "CONFIRMED"
                vol_note = (f"跌破放量（量比 {vol_ratio}x，賣壓沉重）；弧心量縮"
                            if is_vol_burst else
                            f"目前量比 {vol_ratio}x（觀察是否迅速站回）；弧心量縮")
            else:
                badge, color, status = "🟠 圓弧頂 (碗形頂) 回測頸線警戒", "#F59E0B", "FORMING"
                vol_note = f"目前量比 {vol_ratio}x（緊盯 {neck_r} 元支撐防守）；弧心量縮"
            detail = (f"左緣 {neck_r} 元、弧頂 {arc_price} 元，{bars} 根 K 線緩升緩跌成倒碗形"
                      f"（弧高 {depth_pct}%），"
                      + (f"已跌破頸線，等距下跌測幅約 {target} 元。"
                         if confirmed else
                         f"回測頸線支撐 {neck_r} 元，若有效跌破測幅下看 {target} 元。"))
            rtype = "ROUNDED_TOP"
        results.append({
            "type": rtype, "status": status, "badge": badge, "color": color,
            "direction": PATTERN_PLAIN_DIRECTION[rtype],
            "neckline": neck_r, "target": target,
            "p1": neck_r, "p2": arc_price, "vol_ratio": vol_ratio,
            "vol_note": vol_note, "detail": detail,
            "_dist": abs(curr_close - neckline) / neckline,
        })
    results.sort(key=lambda r: (0 if r["status"] == "CONFIRMED" else 1, r["_dist"]))
    for r in results:
        r.pop("_dist", None)
    return results

# ==============================================================================
# 📦 整理型態候選：箱形 / 上升・下降三角形（試做，純顯示、非買賣訊號）
# ==============================================================================
# 參數口徑（第一期試做，未經回測驗證）：
# - 多視窗 25~70 日（每 5 日一檔），取最佳 1 個候選，避免同股多標籤閃爍。
# - 邊界用 pivot（前後各 2 根）多點最小平方擬合，不用兩點連線；
#   RANSAC 選內點排除內部轉折/異常尖峰，再多點擬合（配對只找內點）。
# - 觸碰容忍度 tol = max(0.5*ATR14, 現價 0.8%)；每側觸碰 >= 3 次、
#   觸碰跨度 >= 12 日、型態跨度 >= 20 日、最後觸碰在近 16 日內。
# - 水平邊：|斜率| <= 0.06%/日；斜邊：上升 >= 0.08%/日、下降 <= -0.08%/日
#   （中間地帶視為不明確，不標）。箱高 3%~20%（更寬視為大波動，不標整理）。
# - 三角形另驗收斂：末端高度 <= 起始 85% 且 >= 30%。
# - 收盤在邊界外 0.3*ATR 以上只標「候選突破/跌破待確認」，不當訊號；
#   超出 0.8 倍箱高視為型態已過期不標。量縮/量比只作註記，不加分。
# - 不進評分、Top3、推播、掃描排序或回測。對稱三角形/楔形/旗形本期不做。

def _linreg(points):
    n = len(points)
    sx = sum(p[0] for p in points)
    sy = sum(p[1] for p in points)
    sxx = sum(p[0] * p[0] for p in points)
    sxy = sum(p[0] * p[1] for p in points)
    den = n * sxx - sx * sx
    if den == 0:
        return 0.0, sy / n
    slope = (n * sxy - sx * sy) / den
    return slope, (sy - slope * sx) / n


def _fit_boundary(points, tol):
    """穩健擬合邊界線，回傳 (slope, intercept, touches, rms) 或 None。

    先以 pivot 配對做 RANSAC 選內點（配對只用來找內點集合），
    再對內點做多點最小平方擬合，不用兩點連線當邊界。
    這樣型態內部的局部轉折（例如跌破前的低高點）不會拉偏邊界，
    避免候選突破標得到、候選跌破卻系統性漏標。
    """
    pts = list(points)
    if len(pts) < 3:
        return None
    best = None
    for a in range(len(pts)):
        for b in range(a + 1, len(pts)):
            (x1, y1), (x2, y2) = pts[a], pts[b]
            if x2 - x1 < 10:
                continue
            slope = (y2 - y1) / (x2 - x1)
            intercept = y1 - slope * x1
            inliers = [p for p in pts if abs(p[1] - (slope * p[0] + intercept)) <= tol]
            if len(inliers) < 3:
                continue
            rms = (sum((p[1] - (slope * p[0] + intercept)) ** 2 for p in inliers)
                   / len(inliers)) ** 0.5
            span = inliers[-1][0] - inliers[0][0]
            score = (len(inliers), -rms, span)  # rms 優先於跨度，避免斜線搶走真邊界
            if best is None or score > best[0]:
                best = (score, inliers)
    if best is None:
        return None
    inliers = best[1]
    for _ in range(2):  # 多點擬合後重算內點，再擬合一次收斂
        slope, intercept = _linreg(inliers)
        refined = [p for p in pts if abs(p[1] - (slope * p[0] + intercept)) <= tol]
        if len(refined) < 3 or refined == inliers:
            break
        inliers = refined
    slope, intercept = _linreg(inliers)
    touches = [p for p in pts if abs(p[1] - (slope * p[0] + intercept)) <= tol]
    if len(touches) < 3:
        return None
    rms = (sum((p[1] - (slope * p[0] + intercept)) ** 2 for p in touches) / len(touches)) ** 0.5
    return slope, intercept, touches, rms


def detect_consolidation_patterns(df_kline):
    """偵測箱形／上升・下降三角形候選，回傳 list[dict]（至多 1 個）。

    試做純顯示：不參與主訊號、評分、Top3、推播、掃描排序或回測。
    文字一律寫「候選」，突破只標待確認，不是買賣訊號。
    """
    if df_kline is None or len(df_kline) < 35:
        return []
    try:
        highs = [float(x) for x in df_kline["High"].tolist()]
        lows = [float(x) for x in df_kline["Low"].tolist()]
        closes = [float(x) for x in df_kline["Close"].tolist()]
        vols = [float(x) for x in df_kline["Volume"].tolist()]
    except Exception:
        return []
    n = len(closes)
    if closes[-1] <= 0 or any(c != c or c <= 0 for c in closes[-35:]):
        return []
    # ATR14（近 14 日真實區間均值）
    trs = []
    for i in range(max(1, n - 14), n):
        trs.append(max(highs[i] - lows[i], abs(highs[i] - closes[i - 1]),
                       abs(lows[i] - closes[i - 1])))
    atr = sum(trs) / len(trs) if trs else 0.0
    tol = max(0.5 * atr, closes[-1] * 0.008)
    prev5 = vols[-6:-1]
    vol_base = sum(prev5) / len(prev5) if prev5 else 0
    vol_ratio = round(vols[-1] / vol_base, 2) if vol_base > 0 else 1.0

    best = None
    for length in range(70, 24, -5):
        if length > n:
            continue
        start = n - length
        peaks = [(start + i, v) for i, v in _dp_pivots(highs[start:], "peak")]
        troughs = [(start + i, v) for i, v in _dp_pivots(lows[start:], "trough")]
        up = _fit_boundary(peaks, tol)
        lo = _fit_boundary(troughs, tol)
        if not up or not lo:
            continue
        u_slope, u_int, u_touch, u_rms = up
        l_slope, l_int, l_touch, l_rms = lo
        if u_rms > 0.8 * tol or l_rms > 0.8 * tol:
            continue
        if u_touch[-1][0] - u_touch[0][0] < 12 or l_touch[-1][0] - l_touch[0][0] < 12:
            continue
        x0 = max(u_touch[0][0], l_touch[0][0])
        x1 = n - 1
        if x1 - min(u_touch[0][0], l_touch[0][0]) < 20:
            continue
        if max(u_touch[-1][0], l_touch[-1][0]) < n - 16:
            continue  # 最後觸碰太久以前，型態不新鮮
        price = closes[-1]
        u_pct = u_slope / price * 100
        l_pct = l_slope / price * 100
        upper_end = u_slope * x1 + u_int
        lower_end = l_slope * x1 + l_int
        height_start = (u_slope * x0 + u_int) - (l_slope * x0 + l_int)
        height_end = upper_end - lower_end
        if height_start <= 0 or height_end <= 1.5 * tol:
            continue
        height_pct = (height_start + height_end) / 2 / price * 100
        if not (3.0 <= height_pct <= 20.0):
            continue
        flat_u, flat_l = abs(u_pct) <= 0.06, abs(l_pct) <= 0.06
        if flat_u and flat_l:
            if not (0.75 <= height_end / height_start <= 1.33):
                continue
            ptype, label = "BOX", "箱形整理"
        elif flat_u and l_pct >= 0.08:
            if not (0.30 <= height_end / height_start <= 0.85):
                continue
            ptype, label = "ASC_TRIANGLE", "上升三角形"
        elif flat_l and u_pct <= -0.08:
            if not (0.30 <= height_end / height_start <= 0.85):
                continue
            ptype, label = "DESC_TRIANGLE", "下降三角形"
        else:
            continue
        #  containment：型態期間收盤大多落在邊界內
        seg = range(min(u_touch[0][0], l_touch[0][0]), n)
        inside = sum(1 for i in seg
                     if l_slope * i + l_int - tol <= closes[i] <= u_slope * i + u_int + tol)
        if inside / len(list(seg)) < 0.85:
            continue
        # 現價位置：超出太多視為已過期
        if price > upper_end + 0.8 * height_end or price < lower_end - 0.8 * height_end:
            continue
        if price > upper_end + 0.3 * atr:
            status, status_label = "CANDIDATE_BREAKOUT", "候選突破待確認"
        elif price < lower_end - 0.3 * atr:
            status, status_label = "CANDIDATE_BREAKDOWN", "候選跌破待確認"
        else:
            status, status_label = "CANDIDATE_FORMING", "形成中"
        seg_vols = vols[start:]
        half = len(seg_vols) // 2
        first_v = sum(seg_vols[:half]) / half if half else 0
        second_v = sum(seg_vols[half:]) / (len(seg_vols) - half) if len(seg_vols) > half else 0
        shrink = round(second_v / first_v, 2) if first_v > 0 else 1.0
        score = (len(u_touch) + len(l_touch)) * 10 + (x1 - x0) / 10 \
            - (u_rms + l_rms) / tol * 5
        cand = {
            "type": ptype, "status": status,
            "direction": PATTERN_PLAIN_DIRECTION[ptype],
            "badge": f"📦 {label}候選（{status_label}）",
            "color": "#A78BFA",
            "upper": round(upper_end, 2), "lower": round(lower_end, 2),
            "upper_touches": len(u_touch), "lower_touches": len(l_touch),
            "span_days": int(x1 - min(u_touch[0][0], l_touch[0][0]) + 1),
            "height_pct": round(height_pct, 1),
            "vol_ratio": vol_ratio, "vol_shrink_ratio": shrink,
            "atr": round(atr, 2), "tolerance": round(tol, 2),
            "vol_note": (f"整理期後半量／前半量 {shrink}x"
                         f"（{'量縮' if shrink < 0.9 else '量能未明顯收斂'}）；"
                         f"今日量比 {vol_ratio}x（量能只作註記，不加分）"),
            "detail": (f"上緣約 {round(upper_end, 2)} 元（碰 {len(u_touch)} 次）、"
                       f"下緣約 {round(lower_end, 2)} 元（碰 {len(l_touch)} 次），"
                       f"近 {int(x1 - min(u_touch[0][0], l_touch[0][0]) + 1)} 日邊界成形"
                       f"（高度約 {round(height_pct, 1)}%）。"
                       + ("收盤已站上上緣，只是候選突破，要等站穩與量能確認，留意假突破。"
                          if status == "CANDIDATE_BREAKOUT" else
                          "收盤已跌破下緣，只是候選跌破，要等確認是否站回，留意假跌破。"
                          if status == "CANDIDATE_BREAKDOWN" else
                          "還在區間內，方向未定，等收盤有效突破或跌破邊界再判斷。")),
            "_score": score,
        }
        if best is None or score > best["_score"]:
            best = cand
    if best is None:
        return []
    best.pop("_score", None)
    return [best]



def indicator_summary(rows):
    """圖表下方指標重點摘要（純顯示）：rows 為舊→新 dict 序列。

    只整理 MACD／KD／RSI／均線排列現況與近 3 日交叉、超買超賣等
    明顯訊號；不進評分、掃描、推播、紀錄或回測。資料不足或欄位
    缺失時回傳無明顯訊號，不拋例外。
    """
    rows = list(rows or [])
    if rows:
        try:
            last_raw = [float(rows[-1][k]) for k in
                        ("DIF", "DEA", "K", "D", "RSI", "MA5", "MA10", "MA20")]
            if any(v != v or v in (float('inf'), float('-inf')) for v in last_raw):
                raise ValueError
        except (TypeError, ValueError, KeyError):
            return {"has_signal": False, "highlights": [],
                    "lines": ["目前無明顯指標訊號（指標資料不足）"]}
    clean = []
    for r in rows:
        try:
            clean.append({k: float(r[k]) for k in
                          ("DIF", "DEA", "K", "D", "RSI", "MA5", "MA10", "MA20")})
        except (TypeError, ValueError, KeyError):
            continue
    # NaN 會讓比較全為 False，視同缺資料剔除
    clean = [r for r in clean if all(v == v and v not in (float('inf'), float('-inf')) for v in r.values())]
    if not clean:
        return {"has_signal": False, "highlights": [],
                "lines": ["目前無明顯指標訊號（指標資料不足）"]}

    last = clean[-1]
    highlights = []

    def recent_cross(a, b):
        """近 3 根 K 內 a 由下往上／由上往下穿越 b，回傳 'up'/'down'/None。"""
        for i in range(len(clean) - 1, max(0, len(clean) - 4), -1):
            prev, cur = clean[i - 1], clean[i]
            if prev[a] <= prev[b] and cur[a] > cur[b]:
                return "up"
            if prev[a] >= prev[b] and cur[a] < cur[b]:
                return "down"
        return None

    macd_cross = recent_cross("DIF", "DEA")
    if macd_cross == "up":
        highlights.append("MACD 近 3 日黃金交叉（波段動能轉強）")
    elif macd_cross == "down":
        highlights.append("MACD 近 3 日死亡交叉（波段動能轉弱）")

    kd_cross = recent_cross("K", "D")
    if kd_cross == "up":
        highlights.append("KD 近 3 日黃金交叉（短線轉強）")
    elif kd_cross == "down":
        highlights.append("KD 近 3 日死亡交叉（短線轉弱）")
    if last["K"] >= 80:
        highlights.append(f"KD 超買區（K={last['K']:.1f}，留意過熱拉回）")
    elif last["K"] <= 20:
        highlights.append(f"KD 超賣區（K={last['K']:.1f}，留意低檔反彈）")

    if last["RSI"] > 80:
        highlights.append(f"RSI 過熱（{last['RSI']:.1f}，追高風險高）")
    elif last["RSI"] < 40:
        highlights.append(f"RSI 低檔（{last['RSI']:.1f}，屬超跌區）")

    if last["MA5"] > last["MA10"] > last["MA20"]:
        highlights.append("均線多頭排列（5MA＞10MA＞20MA）")
    elif last["MA5"] < last["MA10"] < last["MA20"]:
        highlights.append("均線空頭排列（5MA＜10MA＜20MA）")

    lines = [
        f"MACD：{'DIF 在 DEA 上方（偏多）' if last['DIF'] > last['DEA'] else ('DIF 與 DEA 持平' if last['DIF'] == last['DEA'] else 'DIF 在 DEA 下方（偏空）')}",
        f"KD：K={last['K']:.1f}／D={last['D']:.1f}（{'K 在 D 上方' if last['K'] > last['D'] else ('K 與 D 持平' if last['K'] == last['D'] else 'K 在 D 下方')}）",
        f"RSI(14)：{last['RSI']:.1f}",
        f"均線：5MA {last['MA5']:.1f}／10MA {last['MA10']:.1f}／20MA {last['MA20']:.1f}",
    ]
    if not highlights:
        lines.insert(0, "近 3 日無新交叉或極端區訊號（現況偏向見下）")
    return {"has_signal": bool(highlights), "highlights": highlights, "lines": lines}


def signal_tags(price, ma5, ma10, ma20, dif, dea, k, d, rsi, vol_ratio, support):
    """價格橫幅下精簡標籤列（純顯示）：趨勢/MACD/KD/RSI/量能/支撐。

    tone 只供上色（up=偏多紅、down=偏空綠、warn=警示、flat=中性），
    不進評分、掃描、推播、紀錄或回測。數值缺失時該標籤顯示「—」。
    """
    def _f(v):
        try:
            v = float(v)
        except (TypeError, ValueError):
            return None
        return v if v == v and v not in (float('inf'), float('-inf')) else None

    price, ma5, ma10, ma20 = _f(price), _f(ma5), _f(ma10), _f(ma20)
    dif, dea, k, d, rsi = _f(dif), _f(dea), _f(k), _f(d), _f(rsi)
    vol_ratio, support = _f(vol_ratio), _f(support)
    tags = []

    if price is not None and ma20:
        bias = (price - ma20) / ma20 * 100
        if ma5 and ma10 and ma5 > ma10 > ma20:
            trend, tone = "多頭排列", "up"
        elif ma5 and ma10 and ma5 < ma10 < ma20:
            trend, tone = "空頭排列", "down"
        elif price >= ma20:
            trend, tone = "月線上", "up"
        else:
            trend, tone = "月線下", "down"
        tags.append({"label": "趨勢", "value": f"{trend}（月線乖離 {bias:+.1f}%）", "tone": tone})
    else:
        tags.append({"label": "趨勢", "value": "—", "tone": "flat"})

    if dif is not None and dea is not None:
        if dif > dea:
            tags.append({"label": "MACD", "value": "DIF 在 DEA 上（偏多）", "tone": "up"})
        elif dif < dea:
            tags.append({"label": "MACD", "value": "DIF 在 DEA 下（偏空）", "tone": "down"})
        else:
            tags.append({"label": "MACD", "value": "DIF 與 DEA 持平", "tone": "flat"})
    else:
        tags.append({"label": "MACD", "value": "—", "tone": "flat"})

    if k is not None and d is not None:
        zone = "・超買" if k >= 80 else ("・超賣" if k <= 20 else "")
        tone = "warn" if k >= 80 else ("up" if k > d else ("down" if k < d else "flat"))
        state = "K 在 D 上" if k > d else ("K 在 D 下" if k < d else "K 與 D 持平")
        tags.append({"label": "KD", "value": f"{state} K={k:.1f}／D={d:.1f}{zone}", "tone": tone})
    else:
        tags.append({"label": "KD", "value": "—", "tone": "flat"})

    if rsi is not None:
        zone = "過熱" if rsi > 80 else ("低檔" if rsi < 40 else "中性")
        tone = "warn" if rsi > 80 else ("down" if rsi < 40 else "flat")
        tags.append({"label": "RSI", "value": f"{rsi:.1f}（{zone}）", "tone": tone})
    else:
        tags.append({"label": "RSI", "value": "—", "tone": "flat"})

    if vol_ratio is not None:
        state = "爆量" if vol_ratio > 1.5 else ("量增" if vol_ratio >= 1.15 else ("量縮" if vol_ratio < 0.7 else "溫和"))  # 與橫幅量能診斷門檻一致
        tone = "warn" if vol_ratio > 1.5 else "flat"
        tags.append({"label": "量能", "value": f"量比 {vol_ratio:.2f}x（{state}）", "tone": tone})
    else:
        tags.append({"label": "量能", "value": "—", "tone": "flat"})

    if price is not None and support:
        buffer_pct = (price - support) / price * 100
        if price >= support:
            tags.append({"label": "支撐", "value": f"守住 {support:,.1f}（緩衝 +{buffer_pct:.1f}%）", "tone": "up"})
        else:
            tags.append({"label": "支撐", "value": f"失守 {support:,.1f}（{buffer_pct:.1f}%）", "tone": "down"})
    else:
        tags.append({"label": "支撐", "value": "—", "tone": "flat"})
    return tags
