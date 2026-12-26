import sys, os, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from data_layer import find_downside_support, risk_reward, staged_entry
from ai_cache import rule_template_report

class TestRiskReward(unittest.TestCase):
    def test_support_above_price_uses_lower_candidate(self):
        # 2330 案例：結構支撐 2275.48 在現價 2120 上方，改用下方最近者
        v, name = find_downside_support(2120, {"結構支撐":2275.48,"20MA":2150,"60MA":2275.48,"240MA":1800,"近60日波段低點":1950})
        assert (v, name) == (1950, "近60日波段低點")

    def test_nearest_below_and_min_distance(self):
        v, name = find_downside_support(100, {"20MA":97,"60MA":90,"貼身":99.5})
        assert (v, name) == (97, "20MA")  # 99.5 距離<1% 跳過

    def test_no_candidate_below(self):
        assert find_downside_support(100, {"60MA":110,"240MA":None,"x":float('nan')}) == (None, None)

    def test_rr_no_fake_floor(self):
        r = risk_reward(2120, 2580, 1950)
        assert r["downside_pct"] == 8.02 and r["rr"] == round(r["upside_pct"]/8.02,2)
        assert risk_reward(100, 100, 90)["rr"] is None      # 上檔<=0
        assert risk_reward(100, 120, None)["rr"] is None    # 無下檔支撐
        assert risk_reward(100, 120, 110)["downside_pct"] is None  # 支撐在上方

    def test_staged_decreasing_and_stop_below(self):
        s = staged_entry(2120, 2130, 2150, 1950)  # ma5/ma20 都在上方
        assert s["p1"] >= s["p2"] >= s["p3"] > s["stop"]
        assert s["p3"] == 1950 and s["stop"] == 1891.5
        s2 = staged_entry(100, 99, 95, 90)
        assert (s2["p1"], s2["p2"], s2["p3"]) == (99, 95, 90)

    def test_staged_none_without_support(self):
        assert staged_entry(100, 99, 95, None)["p3"] is None
        assert staged_entry(100, 99, 95, 110)["p3"] is None

    def test_rule_template_rr_none_not_aggressive(self):
        t = rule_template_report("X", 100, 1, 95, 5, 60, 1.3, None, None, "", "")
        assert "積極買進" not in t and "不適用" in t
        t2 = rule_template_report("X", 100, 1, 95, 5, 60, 1.3, 90, 2.0, "", "")
        assert "積極買進" in t2

if __name__=='__main__': unittest.main()
