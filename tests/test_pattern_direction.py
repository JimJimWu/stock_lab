# -*- coding: utf-8 -*-
"""型態白話方向錨點：每種已實作型態都要有偏漲/偏跌/方向未定白話。"""
import os
import unittest

from signals import PATTERN_PLAIN_DIRECTION


class TestPatternPlainDirection(unittest.TestCase):
    def test_all_implemented_patterns_have_plain_direction(self):
        expected = {
            "W_BOTTOM": "偏漲",
            "ROUNDED_BOTTOM": "偏漲",
            "ASC_TRIANGLE": "偏漲",
            "M_TOP": "偏跌",
            "ROUNDED_TOP": "偏跌",
            "DESC_TRIANGLE": "偏跌",
            "BOX": "方向未定",
        }
        for ptype, word in expected.items():
            self.assertIn(ptype, PATTERN_PLAIN_DIRECTION)
            self.assertTrue(
                PATTERN_PLAIN_DIRECTION[ptype].startswith(word),
                f"{ptype} 應以 {word} 開頭：{PATTERN_PLAIN_DIRECTION[ptype]}",
            )

    def test_box_mentions_both_breakout_directions(self):
        self.assertIn("突破上緣偏漲", PATTERN_PLAIN_DIRECTION["BOX"])
        self.assertIn("跌破下緣偏跌", PATTERN_PLAIN_DIRECTION["BOX"])

    def test_app_cards_show_direction_and_warning(self):
        app_path = os.path.join(os.path.dirname(__file__), "..", "app.py")
        with open(app_path, encoding="utf-8") as f:
            app = f.read()
        # 兩種卡片（反轉型態＋整理候選）都要顯示白話方向
        self.assertGreaterEqual(app.count("白話方向"), 2)
        self.assertIn("偏漲≠一定漲", app)
        self.assertIn("未突破／跌破邊界前不進場", app)
        self.assertIn("未突破／跌破頸線前不進場", app)


if __name__ == "__main__":
    unittest.main()
