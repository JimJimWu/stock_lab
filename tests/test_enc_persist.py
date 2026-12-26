"""百科錯誤持久顯示與總時限（2026-12-26 4958 失敗訊息被 rerun 吞掉）。"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ai_cache import (AI_CALL_TIMEOUT, AI_TOTAL_TIMEOUT, AITimeoutError,
                      call_ai_with_timeout, encyclopedia_result_for,
                      format_ai_error, record_encyclopedia_result)


class TestEncPersist(unittest.TestCase):
    def test_timeouts_below_schedule_wait(self):
        # 總時限必須小於排程單檔等待 3 分鐘，錯誤才浮得出來
        assert AI_CALL_TIMEOUT == 90
        assert AI_TOTAL_TIMEOUT == 120
        assert AI_TOTAL_TIMEOUT < 180


    def test_result_persists_across_reruns(self):
        state = {}
        record_encyclopedia_result(state, "4958", False,
                                   "模型 gemini-2.5-flash／AITimeoutError：逾時",
                                   "10:20:00")
        # 模擬多次 rerun：state 不變、按鈕回傳 False，結果仍取得
        for _ in range(3):
            r = encyclopedia_result_for(state, "4958")
            assert r is not None and r["success"] is False
            assert "AITimeoutError" in r["message"] and r["when"] == "10:20:00"


    def test_result_isolated_per_stock(self):
        state = {}
        record_encyclopedia_result(state, "4958", False, "失敗")
        assert encyclopedia_result_for(state, "2330") is None
        assert encyclopedia_result_for({}, "4958") is None


    def test_new_result_overwrites_old(self):
        state = {}
        record_encyclopedia_result(state, "4958", False, "失敗")
        record_encyclopedia_result(state, "4958", True, "✅ 建檔成功")
        r = encyclopedia_result_for(state, "4958")
        assert r["success"] is True and "成功" in r["message"]


    def test_format_ai_error_has_model_and_type(self):
        msg = format_ai_error("gemini-2.5-flash", AITimeoutError("逾時未回傳"))
        assert "gemini-2.5-flash" in msg and "AITimeoutError" in msg
        assert "逾時未回傳" in msg


    def test_total_timeout_caps_retry(self):
        # 503 重試路徑：sleep < per_attempt 確保真的走到重試，
        # 且每次嘗試的 timeout 不超過總時限剩餘
        import time
        calls = []

        def always_503(t):
            calls.append(t)
            time.sleep(0.01)
            raise RuntimeError("503 unavailable")

        try:
            call_ai_with_timeout(always_503, per_attempt_timeout=0.04,
                                 total_timeout=0.09, _sleep=lambda x: None)
            assert False, "應拋錯"
        except (AITimeoutError, RuntimeError):
            pass
        assert len(calls) >= 2, "應有重試"
        assert all(c <= 0.09 + 1e-9 for c in calls)


    def test_multi_stock_results_coexist(self):
        # 排程依序跑多檔：4958 失敗不能被下一檔成功覆蓋
        state = {}
        record_encyclopedia_result(state, "4958", False, "失敗")
        record_encyclopedia_result(state, "6282", True, "✅ 成功")
        assert encyclopedia_result_for(state, "4958")["success"] is False
        assert encyclopedia_result_for(state, "6282")["success"] is True


if __name__ == "__main__":
    unittest.main()
