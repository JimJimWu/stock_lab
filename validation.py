# -*- coding: utf-8 -*-
"""Walk-forward 驗證核心（PyBroker 式，2026-12-18 新增）。

目的：回答「訊號勝率是真的，還是樣本太少/某段行情運氣好」。
做法：把回測樣本依時間切成連續的驗證段（folds），逐段看勝率與
平均報酬是否穩定（expanding window：每段的「已知歷史」逐段擴大，
驗證段本身是該段新樣本，不回頭用未來資料）；再用 bootstrap 給
勝率 95% 信賴區間、二項檢定看勝率是否顯著高於 50%。

純 Python 實作（math/random/statistics），不加 scipy 依賴；
不依賴 Streamlit / pandas，可用合成資料單元測試。
本模組只讀回測樣本做統計，不改訊號/評分/掃描定義，
不影響新紀元樣本累積。

樣本格式：dict，至少含
  date: 日期（date/datetime 或可排序字串，如 "2026-12-18"）
  signal: 訊號名稱（字串）
  return_pct: 該持有期報酬率 %（float；None/NaN 視為未到期，剔除）
也接受 (date, signal, return_pct) tuple。

勝的定義：一般訊號報酬 > 0；出貨陷阱是警示，之後跌（報酬 < 0）
才算判對，與儀表板勝率圖口徑一致。0 報酬不算勝、計入分母。
"""
import math
import random
import statistics

MIN_SAMPLES = 30        # 每訊號少於此筆數標示「樣本不足、結論不可靠」
DEFAULT_FOLDS = 4       # walk-forward 驗證段數（樣本少時自動降為 3）
TRAP_KEYWORD = "出貨陷阱"


def is_win(signal, return_pct):
    """單筆是否算判對；陷阱反向（跌才算對），0 報酬不算勝。"""
    if TRAP_KEYWORD in str(signal):
        return return_pct < 0
    return return_pct > 0


def _normalize(samples):
    """統一成 [(date_str, signal, return_pct)]，剔除未到期/壞值並依日期排序。"""
    rows = []
    for s in samples or []:
        if isinstance(s, dict):
            date = s.get("date")
            signal = s.get("signal", "")
            ret = s.get("return_pct")
        else:
            try:
                date, signal, ret = s
            except (TypeError, ValueError):
                continue
        try:
            ret = float(ret)
        except (TypeError, ValueError):
            continue
        if math.isnan(ret) or math.isinf(ret):
            continue
        # date/datetime 取 isoformat 前 10 碼；字串直接用，確保可排序比較
        date_str = str(date)[:10] if date is not None else ""
        rows.append((date_str, str(signal), ret))
    rows.sort(key=lambda r: r[0])
    return rows


def binomial_pvalue_greater(wins, n, p0=0.5):
    """單尾二項檢定 p 值：H0 勝率 = p0，觀察到 >= wins 勝的機率。

    純 Python 精確計算（math.comb），n=0 回傳 None。
    p 值越小，越能排除「勝率其實只有 50%、只是運氣好」。
    """
    if n <= 0:
        return None
    wins = max(0, min(int(wins), n))
    total = 0.0
    for k in range(wins, n + 1):
        total += math.comb(n, k) * (p0 ** k) * ((1.0 - p0) ** (n - k))
    return min(total, 1.0)


def bootstrap_win_rate_ci(win_flags, n_boot=2000, seed=42, alpha=0.05):
    """Bootstrap 勝率信賴區間（百分位法），回傳 (low, high) 比例 0~1。

    固定 seed 讓同一份資料每次算出同一區間（畫面不跳動）。
    無樣本回傳 (None, None)。
    """
    flags = [1 if f else 0 for f in win_flags]
    n = len(flags)
    if n == 0:
        return (None, None)
    rng = random.Random(seed)
    rates = []
    for _ in range(n_boot):
        rates.append(sum(flags[rng.randrange(n)] for _ in range(n)) / n)
    rates.sort()
    lo_idx = int((alpha / 2) * n_boot)
    hi_idx = min(n_boot - 1, int((1 - alpha / 2) * n_boot))
    return (rates[lo_idx], rates[hi_idx])


def _split_folds(rows, n_folds):
    """把已排序 rows 切成 n_folds 個連續段（大小盡量均分，餘數放前面段）。"""
    n = len(rows)
    base, extra = divmod(n, n_folds)
    folds, start = [], 0
    for i in range(n_folds):
        size = base + (1 if i < extra else 0)
        folds.append(rows[start:start + size])
        start += size
    return folds


def _summarize(rows, n_folds, min_samples):
    """單一群組（整體或單一訊號）的驗證摘要。rows 已排序。"""
    n = len(rows)
    flags = [is_win(sig, ret) for _, sig, ret in rows]
    wins = sum(flags)
    win_rate = wins / n if n else None
    avg_return = (sum(ret for _, _, ret in rows) / n) if n else None
    ci_low, ci_high = bootstrap_win_rate_ci(flags)
    p_value = binomial_pvalue_greater(wins, n)
    sufficient = n >= min_samples

    folds = []
    stability_std = None
    if sufficient:
        # 樣本剛過門檻時段數降為 3，避免每段太小、勝率跳動失真
        k = n_folds if n >= n_folds * 10 else max(2, n_folds - 1)
        cum_n, cum_wins = 0, 0
        for i, block in enumerate(_split_folds(rows, k), start=1):
            b_flags = [is_win(sig, ret) for _, sig, ret in block]
            cum_n += len(block)
            cum_wins += sum(b_flags)
            folds.append({
                "fold": i,
                "start_date": block[0][0],
                "end_date": block[-1][0],
                "n": len(block),
                "win_rate": sum(b_flags) / len(block),
                "avg_return": sum(r for _, _, r in block) / len(block),
                # expanding window：截至本段為止的累積（已知歷史逐段擴大）
                "cumulative_n": cum_n,
                "cumulative_win_rate": cum_wins / cum_n,
            })
        if len(folds) >= 2:
            stability_std = statistics.pstdev([f["win_rate"] for f in folds])

    if not sufficient:
        verdict = "樣本不足"
    elif p_value is not None and p_value < 0.05:
        verdict = "顯著高於 50%"
    else:
        verdict = "未顯著"

    return {
        "n": n,
        "wins": wins,
        "win_rate": win_rate,
        "avg_return": avg_return,
        "ci_low": ci_low,
        "ci_high": ci_high,
        "p_value": p_value,
        "sufficient": sufficient,
        "folds": folds,
        "stability_std": stability_std,
        "verdict": verdict,
    }


def walk_forward_validation(samples, n_folds=DEFAULT_FOLDS,
                            min_samples=MIN_SAMPLES):
    """對回測樣本做 walk-forward 驗證，回傳整體 + 各訊號摘要。

    回傳 dict：
      total_n: 有效樣本數（剔除未到期/壞值後）
      min_samples / n_folds: 本次參數
      overall: 整體摘要（陷阱以反向判對計入，見 is_win）
      by_signal: {訊號: 摘要}，依樣本數由多到少
    每份摘要含 n/wins/win_rate/avg_return/ci_low/ci_high/p_value/
    sufficient/folds/stability_std/verdict。
    樣本不足（n < min_samples）的群組 folds 為空、不硬算穩定性，
    verdict 標「樣本不足」；win_rate/CI/p 仍給但僅供參考、不可靠。
    """
    rows = _normalize(samples)
    by_signal_rows = {}
    for row in rows:
        by_signal_rows.setdefault(row[1], []).append(row)
    by_signal = {
        sig: _summarize(sig_rows, n_folds, min_samples)
        for sig, sig_rows in sorted(
            by_signal_rows.items(), key=lambda kv: -len(kv[1]))
    }
    return {
        "total_n": len(rows),
        "min_samples": min_samples,
        "n_folds": n_folds,
        "overall": _summarize(rows, n_folds, min_samples),
        "by_signal": by_signal,
    }
