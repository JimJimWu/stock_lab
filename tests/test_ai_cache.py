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
