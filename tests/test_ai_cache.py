import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ai_cache import encyclopedia_fresh, report_fingerprint, should_reuse

BASE = {"price": 2115.0, "rsi": 36.53, "bias": -2.34, "flow": "流向比 +56%"}


class TestAiCache(unittest.TestCase):
    def test_same_inputs_same_fingerprint(self):
        assert report_fingerprint("2330", "2026-12-21", BASE) == \
            report_fingerprint("2330", "2026-12-21", dict(BASE))


    def test_small_price_move_reuses(self):
        moved = dict(BASE, price=2115.4, rsi=36.54)
        assert report_fingerprint("2330", "2026-12-21", BASE) == \
            report_fingerprint("2330", "2026-12-21", moved)


    def test_date_or_big_change_new_fingerprint(self):
        assert report_fingerprint("2330", "2026-12-21", BASE) != \
            report_fingerprint("2330", "2026-12-22", BASE)
        assert report_fingerprint("2330", "2026-12-21", BASE) != \
            report_fingerprint("2330", "2026-12-21", dict(BASE, price=2200.0))


    def test_should_reuse(self):
        fp = report_fingerprint("2330", "2026-12-21", BASE)
        assert should_reuse({"fingerprint": fp, "content": "報告"}, fp)
        assert not should_reuse({"content": "舊報告無指紋"}, fp)
        assert not should_reuse(None, fp)
        assert not should_reuse({"fingerprint": fp, "content": " "}, fp)


    def test_encyclopedia_fresh(self):
        assert encyclopedia_fresh({"last_updated": "2026-12-21"}, "2026-12-21")
        assert not encyclopedia_fresh({"last_updated": "2026-12-20"}, "2026-12-21")
        assert not encyclopedia_fresh(None, "2026-12-21")

if __name__ == "__main__":
    unittest.main()


class TestGuardAndTemplate(unittest.TestCase):
    def test_guard_blocks_recent(self):
        from ai_cache import encyclopedia_guard
        ok, days, _ = encyclopedia_guard({"last_updated": "2026-12-10"}, "2026-12-21")
        self.assertFalse(ok); self.assertEqual(days, 11)
    def test_guard_force_and_old(self):
        from ai_cache import encyclopedia_guard
        self.assertTrue(encyclopedia_guard({"last_updated": "2026-12-10"}, "2026-12-21", force=True)[0])
        self.assertTrue(encyclopedia_guard({"last_updated": "2026-11-01"}, "2026-12-21")[0])
        self.assertTrue(encyclopedia_guard({"last_updated": "2026-12-01"}, "2026-12-21")[0])  # 滿20天允許
        self.assertFalse(encyclopedia_guard({"last_updated": "2026-12-02"}, "2026-12-21")[0])  # 19天擋下
        self.assertTrue(encyclopedia_guard(None, "2026-12-21")[0])
    def test_template_no_ai(self):
        from ai_cache import rule_template_report
        t = rule_template_report("2330 台積電", 2100, 1.0, 2000, 5, 60, 1.3, 1950, 2.0, "流入", "毛利佳")
        self.assertIn("規則模板", t); self.assertIn("積極買進", t)
        hot = rule_template_report("X", 100, 3, 90, 12, 80, 2, 85, 1, "", "")
        self.assertIn("觀望勿追", hot)


class TestParseAiJson(unittest.TestCase):
    def test_normal_and_fenced(self):
        from ai_cache import parse_ai_json
        self.assertEqual(parse_ai_json('{"a": "甲", "competitors": ["乙"]}'),
                         {"a": "甲", "competitors": ["乙"]})
        self.assertEqual(parse_ai_json('```json\n{"a": 1}\n```'), {"a": 1})

    def test_truncated_mid_string_keeps_fields(self):
        from ai_cache import parse_ai_json
        obj = parse_ai_json('{"company_brief": "台達電電源供應器龍頭", "drivers": "AI 伺服器需求成')
        self.assertEqual(obj["company_brief"], "台達電電源供應器龍頭")
        self.assertIn("AI 伺服器", obj["drivers"])

    def test_truncated_list_and_dangling_key(self):
        from ai_cache import parse_ai_json
        self.assertEqual(parse_ai_json('{"a": "x", "competitors": ["甲", "乙'),
                         {"a": "x", "competitors": ["甲", "乙"]})
        self.assertEqual(parse_ai_json('{"a": "x", "drivers":'), {"a": "x"})
        self.assertEqual(parse_ai_json('{"a": "x",'), {"a": "x"})

    def test_unrepairable_returns_none(self):
        from ai_cache import parse_ai_json
        self.assertIsNone(parse_ai_json(""))
        self.assertIsNone(parse_ai_json("完全不是 JSON"))
        self.assertIsNone(parse_ai_json("[1, 2, 3]"))
