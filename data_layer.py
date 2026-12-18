# -*- coding: utf-8 -*-
"""共用計算層（第十批重構）：app/auto_scan 原本各一份的純計算函式。

行為與重構前一致：calculate_composite_score 兩邊僅註解差異；
calculate_structural_support 兩邊僅變數命名差異。
未統一者（行為本來不同，保留各自版本）：get_yahoo_web_quote_from_df
（auto_scan 另抓 ticker.info 昨收）、get_stock_df/get_analysis_data/
get_financial_margin_trend（app 有快取層）、load_stock_dict（app 含雲端同步）。
"""
from signals import flow_score


def calculate_composite_score(
    flow_ratio,
    volume_ratio,
    is_long_term_growth=False,
    is_q_dip=False,
    signal_type="",
):
  if flow_ratio is None:
    flow_ratio = 0
  if volume_ratio is None:
    volume_ratio = 1.0

  chip_score = flow_score(flow_ratio)  # 修 P1-2：流向比正規化，權重不變

  if (
      "惜售" in signal_type
      or "潛龍" in signal_type
      or "背離" in signal_type
      or volume_ratio < 0.7
  ):
    vol_score = min(max((0.7 - volume_ratio) / 0.7 * 100, 0), 100)
  else:
    vol_score = min(max((volume_ratio - 1.15) / (3.0 - 1.15) * 100, 0), 100)

  base_score = (chip_score * 0.50) + (vol_score * 0.35)
  resonance_bonus = 30.0 if "共振" in signal_type else 0.0
  fin_bonus = 15.0 if is_long_term_growth else (10.0 if is_q_dip else 0.0)
  return round(min(base_score + resonance_bonus + fin_bonus, 100.0), 2)


def calculate_structural_support(df):
    try:
        if df is None or df.empty or len(df) < 20:
            fallback_price = float(df['Close'].iloc[-1]) * 0.95 if df is not None and not df.empty else 0.0
            return round(fallback_price, 2), "基礎價格支撐"

        calc_df = df.copy()
        current_close = float(calc_df['Close'].iloc[-1])

        ma20 = float(calc_df['Close'].tail(20).mean())
        ma60 = float(calc_df['Close'].tail(60).mean()) if len(calc_df) >= 60 else ma20

        calc_df['Prev_Close'] = calc_df['Close'].shift(1)
        calc_df['TR1'] = calc_df['High'] - calc_df['Low']
        calc_df['TR2'] = (calc_df['High'] - calc_df['Prev_Close']).abs()
        calc_df['TR3'] = (calc_df['Low'] - calc_df['Prev_Close']).abs()
        calc_df['TR'] = calc_df[['TR1', 'TR2', 'TR3']].max(axis=1)
        atr_14 = float(calc_df['TR'].tail(14).mean())

        highest_close_20 = float(calc_df['Close'].tail(20).max())
        atr_support = highest_close_20 - (2.5 * atr_14)

        if current_close >= ma60 * 1.10:
            structural_support = max(ma60, (ma20 * 0.5 + atr_support * 0.5))
            logic_desc = f"波段多頭結構｜結合 20MA留倉線 ({round(ma20, 1)}元) 與 ATR波動底線 ({round(atr_support, 1)}元)"
        else:
            structural_support = ma60
            logic_desc = f"中長線價值中樞｜以 60MA季線實質留倉成本 ({round(ma60, 1)}元) 為關鍵多空分水嶺"

        return round(float(structural_support), 2), logic_desc

    except Exception:
        fallback = float(df['Close'].iloc[-1]) * 0.95 if df is not None and not df.empty else 0.0
        return round(fallback, 2), "系統預設支撐"
