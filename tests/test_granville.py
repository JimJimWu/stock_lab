import os,sys,unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pandas as pd
from signals import detect_granville_signals, granville_annotation
from signal_log import signal_key_from_desc

def df(closes, ma20s, opens=None):
    n=len(closes)
    return pd.DataFrame({"Close":closes,"Open":opens or closes,
        "High":closes,"Low":closes,"Volume":[1000]*n,"MA20":ma20s})

def codes(d): return [s["code"] for s in detect_granville_signals(d)]

class TestGranville(unittest.TestCase):
    def test_g1(self):
        closes=[90]*28+[95,102]; ma=[110,109,108,107,106,105]+[104]*22+[100,100]
        # ma5_ago(index24)=104 > prev_ma=103, prev_close95<=103, curr102>100 red
        assert "G1_BUY" in codes(df(closes,ma,[90]*29+[100]))
    def test_g1_negative_ma_still_falling(self):
        closes=[90]*28+[95,102]; ma=[110]*28+[105,100]
        assert "G1_BUY" not in codes(df(closes,ma,[90]*29+[100]))
    def test_g5(self):
        closes=[110]*29+[98]; ma=[100]*30
        assert "G5_SELL" in codes(df(closes,ma))
    def test_g5_negative_ma_falling(self):
        closes=[110]*29+[98]; ma=[110]*28+[105,100]
        assert "G5_SELL" not in codes(df(closes,ma))
    def test_g6(self):
        closes=[90]*29+[99]; ma=[110]*28+[102,100]
        assert "G6_SELL" in codes(df(closes,ma))
    def test_g6_negative_far_below(self):
        closes=[90]*29+[90]; ma=[110]*28+[102,100]
        assert "G6_SELL" not in codes(df(closes,ma))
    def test_g7(self):
        closes=[90]*28+[105,98]; ma=[110]*28+[102,100]
        assert "G7_SELL" in codes(df(closes,ma))
    def test_g7_negative_ma_rising(self):
        closes=[90]*28+[105,98]; ma=[90]*28+[99,100]
        assert "G7_SELL" not in codes(df(closes,ma))
    def test_existing_rules_kept(self):
        assert "G8_WARN" in codes(df([100]*29+[115],[100]*30))
        assert "G4_REBOUND" in codes(df([100]*29+[85],[100]*30))
        assert "G2_BUY" in codes(df([105]*29+[101],[100]*30))
    def test_annotation_and_dedup_key(self):
        d=df([100]*29+[115],[100]*30)
        assert granville_annotation(d)=="同時符合葛蘭碧⑧"
        k1=signal_key_from_desc("x 表面型態：強勢突破｜同時符合葛蘭碧⑧")
        k2=signal_key_from_desc("x 表面型態：強勢突破")
        assert k1==k2=="強勢突破"
    def test_short_df(self):
        assert detect_granville_signals(df([1,2],[1,2]))==[]

if __name__=='__main__': unittest.main()
