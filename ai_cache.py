"""AI 報告省 token：輸入指紋與重用判定（純函式，可獨立測試）。

原則：只有按按鈕才呼叫 AI（app.py 既有行為）；同一檔、同一天、
關鍵輸入沒實質變化時直接重用已存報告，不再呼叫 Gemini。
指紋對價格/指標先粗化（價格取整、比率取 1 位小數），盤中微小跳動
不會讓快取失效；日期不同或關鍵值明顯改變才重新生成。
"""
import hashlib
import json
import re


def _scan_json_state(text):
    """回傳 (未閉合括號堆疊, 是否在字串內)。"""
    stack, in_str, esc = [], False, False
    for ch in text:
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch in "{[":
            stack.append(ch)
        elif ch in "}]" and stack:
            stack.pop()
    return stack, in_str


def parse_ai_json(text):
    """解析 AI 回傳 JSON；截斷時修補尾端保留可解析欄位，修不好回 None。

    百科多欄位 JSON 若被 max_output_tokens 截斷，常停在字串中途或
    逗號/冒號後。修補：關閉未閉合字串、移除懸空的 key/逗號/冒號、
    補齊括號。只接受 dict 結果，避免壞資料寫入百科。
    """
    if not text or not str(text).strip():
        return None
    s = re.sub(r"^```(?:json)?\s*|\s*```$", "", str(text).strip(),
               flags=re.IGNORECASE)
    start = s.find("{")
    if start < 0:
        return None
    s = s[start:]
    for _ in range(12):
        try:
            obj = json.loads(s)
            return obj if isinstance(obj, dict) else None
        except Exception:
            pass
        stack, in_str = _scan_json_state(s)
        if in_str:
            s = s.rstrip("\\") + '"'
            continue
        trimmed = s.rstrip()
        # 懸空 key（截斷在 "key" 或 "key": 之後）整段移除；
        # 僅限物件情境，陣列元素（如 competitors）要保留
        m = re.search(r',\s*"[^"]*"\s*:?\s*$', trimmed) \
            if stack and stack[-1] == "{" else None
        if m:
            s = trimmed[:m.start()]
            continue
        if trimmed.endswith((",", ":")):
            s = trimmed[:-1]
            continue
        if stack:
            s = trimmed + "".join("}" if c == "{" else "]"
                                  for c in reversed(stack))
            continue
        return None
    return None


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


def encyclopedia_guard(entry, today_str, force=False, min_days=20):
    """百科低頻更新守門：距上次更新 < min_days 天且未強制 → 不允許重跑 AI。

    回傳 (allowed, days_old, message)。無紀錄/日期無法解析 → 允許（首次建檔）。
    產業百科（價值鏈/競爭對手等）變化慢，20 天更新一次即可，省 token。
    """
    import datetime as _dt
    if not entry:
        return True, None, "尚無百科，可建檔"
    try:
        last = _dt.date.fromisoformat(str(entry.get("last_updated", ""))[:10])
        today = _dt.date.fromisoformat(str(today_str)[:10])
    except Exception:
        return True, None, "更新日期不明，可更新"
    days = (today - last).days
    if days >= min_days:
        return True, days, f"距上次更新 {days} 天，可更新"
    if force:
        return True, days, f"距上次更新僅 {days} 天，已強制更新"
    return False, days, (f"距上次更新僅 {days} 天（建議 {min_days} 天以上再更新，"
                          "產業資訊變化慢）；如確定要更新請勾選強制更新")


def rule_template_report(stock, price, diff_pct, ma20, bias20, rsi, vol_ratio,
                         support, rr, flow_text, gm_text):
    """規則模板戰略報告（不用 AI、不吃 token）：依乖離/RSI/量比/盈虧比給結論。"""
    try:
        bias = float(bias20); r = float(rsi); vr = float(vol_ratio)
    except Exception:
        bias, r, vr = 0.0, 50.0, 1.0
    try:
        ratio = float(rr)
    except Exception:
        ratio = None  # 風報比不適用：不得推向積極買進
    if bias >= 10 or r >= 75:
        stance = "觀望勿追（乖離/RSI 過熱）"
    elif bias <= -5 and r <= 40:
        stance = "拉回分批佈局（低檔區，仍須守停損）"
    elif bias > 0 and vr >= 1.15 and ratio is not None and ratio >= 1.5:
        stance = "積極買進（站上月線、帶量、盈虧比佳）"
    elif bias < 0:
        stance = "觀望（月線之下，等站回再說）"
    else:
        stance = "拉回分批佈局（中性偏多，不追高）"
    try:
        stop = round(float(support) * 0.97, 2) if support else "—（無下檔支撐，不適用）"
    except Exception:
        stop = "—（無下檔支撐，不適用）"
    rr_text = f"1:{rr}" if ratio is not None else "不適用（無下檔支撐或上檔空間<=0）"
    return (f"【規則模板報告・不用 AI】{stock} 現價 {price}（{diff_pct}%）\n"
            f"1. 多空位階：{stance}\n"
            f"2. 依據：月線 {ma20}、乖離 {bias20}%、RSI {rsi}、量比 {vol_ratio}x、"
            f"量能流向 {flow_text}、毛利 {gm_text}\n"
            f"3. 紀律：下檔支撐 {support if support else '無'}、盈虧比 {rr_text}、停損參考 {stop}（下檔支撐下 3%）")


# --- AI 呼叫逾時保護（2026-12-26 4958 百科生成卡 50 分鐘）---
# 同步阻塞呼叫若外部服務不回傳，Streamlit 會一直 Running 且無錯誤可顯示。
# 這裡用 thread 守門：逾時就放棄等待並拋 AITimeoutError，讓 UI 能回報
# 「未寫入、可稍後再試」；429（額度）絕不重試洗額度，只重試 500/503
# 這類暫時性伺服器錯誤，且總時限封頂。
import concurrent.futures as _futures
import time as _time

AI_CALL_TIMEOUT = 90       # 單次 AI 呼叫最久等 90 秒
AI_TOTAL_TIMEOUT = 120     # 含重試/換模型的總時限封頂（須小於排程單檔等待 3 分鐘，錯誤才浮得出來）
AI_MAX_ATTEMPTS = 2


class AITimeoutError(TimeoutError):
    """AI 呼叫逾時未回傳（未寫入任何資料，可稍後再試）。"""


def is_quota_error(err):
    s = str(err).lower()
    return "429" in s or "quota" in s or "resource_exhausted" in s


def is_transient_error(err):
    """可重試的暫時性伺服器錯誤（不含 429、不含逾時）。"""
    s = str(err).lower()
    if is_quota_error(err):
        return False
    return any(k in s for k in ("503", "500", "unavailable", "internal error"))


def call_ai_with_timeout(call_fn, per_attempt_timeout=AI_CALL_TIMEOUT,
                         total_timeout=AI_TOTAL_TIMEOUT,
                         max_attempts=AI_MAX_ATTEMPTS, _sleep=_time.sleep):
    """執行 call_fn(timeout_seconds)，逾時/重試規則如上。

    call_fn 應把 timeout_seconds 傳給 SDK（如 request_options），
    thread 守門是第二道防線：SDK 沒在時限內拋錯也強制放棄等待。
    逾時不重試（原呼叫可能仍在消耗額度）；429 不重試；
    500/503 最多重試到 max_attempts 次且不超過 total_timeout。
    """
    deadline = _time.monotonic() + total_timeout
    attempt = 0
    while True:
        attempt += 1
        remaining = deadline - _time.monotonic()
        if remaining <= 0:
            raise AITimeoutError(
                f"AI 呼叫總時限 {total_timeout:.0f} 秒已到，未寫入，可稍後再試")
        timeout = min(per_attempt_timeout, remaining)
        executor = _futures.ThreadPoolExecutor(max_workers=1)
        try:
            future = executor.submit(call_fn, timeout)
            return future.result(timeout=timeout)
        except _futures.TimeoutError:
            raise AITimeoutError(
                f"AI 呼叫逾時（{timeout:.0f} 秒未回傳），未寫入，可稍後再試")
        except Exception as e:
            # SDK 自己的 deadline 先到（504）也歸類逾時，訊息一致
            if "deadline" in str(e).lower() or "504" in str(e):
                raise AITimeoutError("AI 呼叫逾時未回傳，未寫入，可稍後再試")
            remaining = deadline - _time.monotonic()
            if is_transient_error(e) and attempt < max_attempts and remaining > 0:
                _sleep(min(2, remaining))
                continue
            raise
        finally:
            executor.shutdown(wait=False)


# --- 百科生成結果持久顯示（2026-12-26 4958 失敗訊息被 rerun 吞掉）---
# 失敗訊息若只畫在按鈕區塊，下一次 rerun 按鈕回傳 False 就整塊消失，
# 事後只剩「未建檔」無從回溯。結果存進 session_state（dict-like），
# 在按鈕區塊外依股票代號顯示，直到該檔下一次生成覆蓋為止。
ENC_RESULT_KEY = "encyclopedia_last_result"


def record_encyclopedia_result(state, sid, success, message, when=""):
    """把生成結果存入 state（session_state 或一般 dict），回傳紀錄。

    per-sid dict：排程一天最多 4 檔依序生成，前一檔的失敗不能被
    後一檔的成功覆蓋掉（單槽記錄正是 4958 教訓的變體）。
    """
    record = {"sid": str(sid), "success": bool(success),
              "message": str(message)[:500], "when": str(when)}
    results = state.get(ENC_RESULT_KEY)
    if not isinstance(results, dict):
        results = {}
    results[str(sid)] = record
    state[ENC_RESULT_KEY] = results
    return record


def encyclopedia_result_for(state, sid):
    """取該檔最近一次生成結果；別檔的結果不顯示，避免殘影誤導。"""
    results = state.get(ENC_RESULT_KEY) if hasattr(state, "get") else None
    if not isinstance(results, dict):
        return None
    return results.get(str(sid))


def format_ai_error(model_name, err):
    """錯誤原文含模型名與例外類型，方便分辨額度/逾時/解析。"""
    return f"模型 {model_name}／{type(err).__name__}：{err}"
