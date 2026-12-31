# -*- coding: utf-8 -*-
"""tw_time 單元測試：時區、交易時段邊界、補 K 決策、欄名賦值、覆寫檢查。"""
import datetime
import unittest

import pandas as pd

from tw_time import (
    TW_TZ,
    apply_ohlcv_row,
    autorefresh_interval_ms,
    is_market_holiday,
    cache_ttl_seconds,
    decide_kline_action,
    has_opened_today,
    intraday_has_today,
    is_trading_hours,
    now_tw,
    overwrite_last_row_if_today,
    today_tw,
)

# 2026-12-18 是週五；12-19 週六、12-20 週日、12-21 週一
FRI = datetime.date(2026, 12, 18)
SAT = datetime.date(2026, 12, 19)
SUN = datetime.date(2026, 12, 20)
MON = datetime.date(2026, 12, 21)


def tw_dt(d, hh, mm):
    return datetime.datetime(d.year, d.month, d.day, hh, mm, tzinfo=TW_TZ)


class TestTimezone(unittest.TestCase):
    def test_now_tw_is_taipei(self):
        n = now_tw()
        self.assertEqual(n.utcoffset(), datetime.timedelta(hours=8))
        self.assertEqual(today_tw(), n.date())

    def test_utc_input_converted(self):
        # UTC 01:00 = 台灣 09:00，週五盤中
        utc = datetime.datetime(2026, 12, 18, 1, 0, tzinfo=datetime.timezone.utc)
        self.assertTrue(is_trading_hours(utc))
        # UTC 前一天 16:30 = 台灣週五 00:30，盤前
        utc2 = datetime.datetime(2026, 12, 17, 16, 30, tzinfo=datetime.timezone.utc)
        self.assertFalse(is_trading_hours(utc2))


class TestTradingHours(unittest.TestCase):
    def test_boundaries(self):
        self.assertFalse(is_trading_hours(tw_dt(FRI, 8, 59)))
        self.assertTrue(is_trading_hours(tw_dt(FRI, 9, 0)))
        self.assertTrue(is_trading_hours(tw_dt(FRI, 13, 35)))
        self.assertFalse(is_trading_hours(tw_dt(FRI, 13, 36)))

    def test_weekend(self):
        self.assertFalse(is_trading_hours(tw_dt(SAT, 10, 0)))
        self.assertFalse(is_trading_hours(tw_dt(SUN, 10, 0)))
        self.assertTrue(is_trading_hours(tw_dt(MON, 10, 0)))

    def test_has_opened_and_ttl(self):
        self.assertFalse(has_opened_today(tw_dt(FRI, 8, 59)))
        self.assertTrue(has_opened_today(tw_dt(FRI, 9, 0)))
        self.assertTrue(has_opened_today(tw_dt(FRI, 14, 30)))  # 收盤後仍算已開盤
        self.assertFalse(has_opened_today(tw_dt(SAT, 14, 30)))
        self.assertEqual(cache_ttl_seconds(tw_dt(FRI, 10, 0)), 300)
        self.assertEqual(cache_ttl_seconds(tw_dt(FRI, 14, 30)), 3600)
        self.assertEqual(cache_ttl_seconds(tw_dt(SAT, 10, 0)), 3600)


class TestIntradaySignal(unittest.TestCase):
    def test_has_today(self):
        idx = pd.DatetimeIndex([tw_dt(FRI, 9, 1), tw_dt(FRI, 10, 0)])
        self.assertTrue(intraday_has_today(idx, today=FRI))

    def test_only_yesterday_holiday(self):
        idx = pd.DatetimeIndex([tw_dt(datetime.date(2026, 12, 17), 13, 30)])
        self.assertFalse(intraday_has_today(idx, today=FRI))

    def test_empty_and_none(self):
        self.assertFalse(intraday_has_today(pd.DatetimeIndex([]), today=FRI))
        self.assertFalse(intraday_has_today(None, today=FRI))


class TestDecideKlineAction(unittest.TestCase):
    def test_weekend_no_append(self):
        action, _ = decide_kline_action(FRI, now=tw_dt(SAT, 10, 0), traded_today=True)
        self.assertEqual(action, "skip")

    def test_premarket_no_append(self):
        action, _ = decide_kline_action(
            datetime.date(2026, 12, 17), now=tw_dt(FRI, 8, 30), traded_today=True
        )
        self.assertEqual(action, "skip")

    def test_no_trading_signal_no_append(self):
        # 平日已開盤但無交易訊號（假日/停牌）→ 不補假 K
        for signal in (False, None):
            action, _ = decide_kline_action(
                datetime.date(2026, 12, 17), now=tw_dt(FRI, 10, 0), traded_today=signal
            )
            self.assertEqual(action, "skip")

    def test_intraday_append(self):
        action, _ = decide_kline_action(
            datetime.date(2026, 12, 17), now=tw_dt(FRI, 10, 0), traded_today=True
        )
        self.assertEqual(action, "append")

    def test_after_close_append(self):
        # 收盤後日 K 尚未入庫但今日有交易 → 補
        action, _ = decide_kline_action(
            datetime.date(2026, 12, 17), now=tw_dt(FRI, 14, 30), traded_today=True
        )
        self.assertEqual(action, "append")

    def test_update_today_row(self):
        action, _ = decide_kline_action(FRI, now=tw_dt(FRI, 10, 0))
        self.assertEqual(action, "update")

    def test_future_row_skip(self):
        action, _ = decide_kline_action(MON, now=tw_dt(FRI, 10, 0), traded_today=True)
        self.assertEqual(action, "skip")


def make_df(last_date):
    idx = pd.DatetimeIndex(
        [pd.Timestamp(last_date, tz=TW_TZ)]
    )
    return pd.DataFrame(
        {
            "Open": [100.0],
            "High": [101.0],
            "Low": [99.0],
            "Close": [100.5],
            "Volume": [1000.0],
            "Dividends": [0.0],
            "Stock Splits": [0.0],
        },
        index=idx,
    )


class TestApplyRow(unittest.TestCase):
    def test_append_with_extra_columns(self):
        df = make_df(datetime.date(2026, 12, 17))
        ts = pd.Timestamp(FRI, tz=TW_TZ)
        apply_ohlcv_row(
            df, ts, {"Open": 102.0, "High": 103.0, "Low": 101.0, "Close": 102.5, "Volume": 500.0}
        )
        self.assertEqual(len(df), 2)
        row = df.loc[ts]
        self.assertEqual(row["Close"], 102.5)
        self.assertEqual(row["Dividends"], 0.0)
        self.assertEqual(row["Stock Splits"], 0.0)
        # 舊列不被動到
        self.assertEqual(df.iloc[0]["Close"], 100.5)


class TestOverwriteGuard(unittest.TestCase):
    def test_overwrite_today_row(self):
        df = make_df(FRI)
        done, _ = overwrite_last_row_if_today(df, {"Close": 105.0}, now=tw_dt(FRI, 14, 30))
        self.assertTrue(done)
        self.assertEqual(df.iloc[-1]["Close"], 105.0)

    def test_no_overwrite_yesterday_row_on_holiday(self):
        # 假日掃描：最後一列是前一交易日，不可覆寫
        df = make_df(datetime.date(2026, 12, 17))
        done, _ = overwrite_last_row_if_today(df, {"Close": 105.0}, now=tw_dt(FRI, 14, 30))
        self.assertFalse(done)
        self.assertEqual(df.iloc[-1]["Close"], 100.5)

    def test_no_overwrite_premarket(self):
        df = make_df(FRI)
        done, _ = overwrite_last_row_if_today(df, {"Close": 105.0}, now=tw_dt(FRI, 8, 30))
        self.assertFalse(done)
        self.assertEqual(df.iloc[-1]["Close"], 100.5)

    def test_none_values_ignored(self):
        df = make_df(FRI)
        done, _ = overwrite_last_row_if_today(
            df, {"Close": None, "High": 106.0}, now=tw_dt(FRI, 10, 0)
        )
        self.assertTrue(done)
        self.assertEqual(df.iloc[-1]["Close"], 100.5)
        self.assertEqual(df.iloc[-1]["High"], 106.0)


class TestAutorefreshInterval(unittest.TestCase):
    """休市不重複刷新：盤中 15 分鐘，休市只排下個開盤醒來一次。"""

    def test_trading_hours_refreshes_every_15_min(self):
        self.assertEqual(autorefresh_interval_ms(tw_dt(FRI, 9, 0)), 900_000)
        self.assertEqual(autorefresh_interval_ms(tw_dt(FRI, 10, 0)), 900_000)
        self.assertEqual(autorefresh_interval_ms(tw_dt(FRI, 13, 35)), 900_000)

    def test_holiday_wakes_next_trading_day_open(self):
        # 2026-12-25 週五行憲紀念日休市 → 下個交易日 12-28 週一 09:00
        holiday = datetime.date(2026, 12, 25)
        self.assertTrue(is_market_holiday(holiday))
        interval = autorefresh_interval_ms(tw_dt(holiday, 12, 23))
        expected = int(
            (tw_dt(datetime.date(2026, 12, 28), 9, 0) - tw_dt(holiday, 12, 23))
            .total_seconds() * 1000
        ) + 2000
        self.assertEqual(interval, expected)
        self.assertGreater(interval, 900_000)

    def test_weekend_and_after_close_wake_monday(self):
        monday_open = tw_dt(MON, 9, 0)
        for moment in (tw_dt(FRI, 13, 36), tw_dt(SAT, 10, 0), tw_dt(SUN, 23, 0)):
            expected = int((monday_open - moment).total_seconds() * 1000) + 2000
            self.assertEqual(autorefresh_interval_ms(moment), expected)

    def test_premarket_wakes_at_open_same_day(self):
        moment = tw_dt(MON, 8, 0)
        self.assertEqual(
            autorefresh_interval_ms(moment), 3600 * 1000 + 2000
        )

    def test_new_year_holiday_and_lunar_new_year(self):
        # 2027-01-01 週五開國紀念日 → 01-04 週一開始交易
        moment = tw_dt(datetime.date(2027, 1, 1), 10, 0)
        expected = int(
            (tw_dt(datetime.date(2027, 1, 4), 9, 0) - moment).total_seconds() * 1000
        ) + 2000
        self.assertEqual(autorefresh_interval_ms(moment), expected)
        # 2027 春節 02-02～02-10 休市 → 02-11 週四開始交易
        moment = tw_dt(datetime.date(2027, 2, 4), 10, 0)
        expected = int(
            (tw_dt(datetime.date(2027, 2, 11), 9, 0) - moment).total_seconds() * 1000
        ) + 2000
        self.assertEqual(autorefresh_interval_ms(moment), expected)

    def test_holiday_premarket_wakes_next_trading_day(self):
        # 假日盤前不能醒在當日 09:00（當天根本沒開盤）
        moment = tw_dt(datetime.date(2026, 12, 25), 8, 0)
        expected = int(
            (tw_dt(datetime.date(2026, 12, 28), 9, 0) - moment).total_seconds() * 1000
        ) + 2000
        self.assertEqual(autorefresh_interval_ms(moment), expected)

    def test_longest_holiday_interval_capped(self):
        # 2026 春節前最後交易日 02-11 收盤後 → 02-23 開盤，約 11.8 天，
        # 必須封頂 7 天，避免超過瀏覽器 setInterval 上限 wrap 成閃爍迴圈
        moment = tw_dt(datetime.date(2026, 2, 11), 13, 36)
        self.assertEqual(
            autorefresh_interval_ms(moment), 7 * 24 * 3600 * 1000
        )
        self.assertLess(autorefresh_interval_ms(moment), 2**31 - 1)

    def test_unknown_year_fails_open(self):
        # 假日表未涵蓋的年度（如 2028）平日盤中照常刷新，不誤停交易日
        moment = tw_dt(datetime.date(2028, 1, 3), 10, 0)  # 週一
        self.assertEqual(autorefresh_interval_ms(moment), 900_000)

    def test_trading_day_not_marked_holiday(self):
        self.assertFalse(is_market_holiday(FRI))
        self.assertFalse(is_market_holiday(datetime.date(2027, 1, 4)))
        self.assertFalse(is_market_holiday(datetime.date(2027, 2, 11)))


if __name__ == "__main__":
    unittest.main()
