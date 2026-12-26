"""百科/AI 呼叫逾時保護（2026-12-26 4958 生成卡 50 分鐘）。"""
import pathlib
import time
import unittest

from ai_cache import AITimeoutError, call_ai_with_timeout, parse_ai_json

APP = pathlib.Path(__file__).resolve().parent.parent / "app.py"


class TestAiTimeout(unittest.TestCase):
    def test_timeout_raises_and_does_not_retry(self):
        calls = []
        def hang(t):
            calls.append(t)
            time.sleep(5)
        with self.assertRaisesRegex(AITimeoutError, "未寫入"):
            call_ai_with_timeout(hang, per_attempt_timeout=0.2, total_timeout=1)
        assert len(calls) == 1  # 逾時不重試，原呼叫可能仍耗額度


    def test_quota_429_not_retried(self):
        calls = []
        def quota(t):
            calls.append(t)
            raise RuntimeError("429 quota exceeded")
        with self.assertRaisesRegex(RuntimeError, "429"):
            call_ai_with_timeout(quota, _sleep=lambda s: None)
        assert len(calls) == 1


    def test_transient_503_retried_once_then_succeeds(self):
        calls = []
        def flaky(t):
            calls.append(t)
            if len(calls) == 1:
                raise RuntimeError("503 unavailable")
            return "ok"
        assert call_ai_with_timeout(flaky, _sleep=lambda s: None) == "ok"
        assert len(calls) == 2


    def test_total_deadline_caps_retries(self):
        def always_503(t):
            raise RuntimeError("503 unavailable")
        with self.assertRaises((RuntimeError, AITimeoutError)):
            call_ai_with_timeout(always_503, per_attempt_timeout=0.2,
                                 total_timeout=0.3, max_attempts=5,
                                 _sleep=lambda s: time.sleep(0.2))


    def test_parse_failure_returns_none(self):
        assert parse_ai_json("這不是 JSON") is None
        assert parse_ai_json("") is None


    def test_app_wiring(self):
        src = APP.read_text(encoding="utf-8")
        # 百科與戰略官都走逾時守門並把 timeout 傳給 SDK
        assert src.count("call_ai_with_timeout(") >= 2
        assert src.count('request_options={"timeout": t}') == 2
        # Sheets 讀寫逾時
        assert "client.set_timeout(30)" in src
        # 寫入確認：檢查 sync 回傳，失敗明確回報不假裝成功
        assert "if not sync_all_to_cloud(db, current_dict, updated_industry=[sid]):" in src
        assert "已生成，但雲端寫入未確認成功" in src
        # UI 真實階段、無假進度文案
        assert "on_stage=lambda t, pct=50: prog_bar.progress(pct, text=t)" in src
        assert "正在連網搜尋最新產業動態" not in src
        assert "AI 正在連網深度檢索" not in src


    def test_sdk_deadline_classified_as_timeout(self):
        def deadline(t):
            raise RuntimeError("504 Deadline Exceeded")
        with self.assertRaisesRegex(AITimeoutError, "未寫入"):
            call_ai_with_timeout(deadline, _sleep=lambda s: None)


    def test_write_failure_restores_local_entry(self):
        src = APP.read_text(encoding="utf-8")
        assert "_old_entry = db.get(sid)" in src
        assert "雲端寫入未確認成功" in src
        assert "genai.list_models()" in src and "per_attempt_timeout=30" in src


    def test_lazy_iterator_iteration_inside_guard(self):
        """list_models 回惰性 iterator：迭代必須在守門內，否則逾時擋不住。"""
        def lazy():
            time.sleep(5)
            yield 1
        with self.assertRaises(AITimeoutError):
            call_ai_with_timeout(lambda t: list(lazy()),
                                 per_attempt_timeout=0.2, total_timeout=1)
        src = APP.read_text(encoding="utf-8")
        assert "lambda t: list(genai.list_models())" in src


if __name__ == "__main__":
    unittest.main()
