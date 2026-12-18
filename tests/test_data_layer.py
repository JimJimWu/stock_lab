import os,sys,unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pandas as pd
from data_layer import calculate_composite_score, calculate_structural_support
class TestDataLayer(unittest.TestCase):
    def test_score_cap_and_bonus(self):
        self.assertEqual(calculate_composite_score(0.6,3.0,True,False,"多指標共振"),100.0)
    def test_score_low(self):
        s=calculate_composite_score(-0.3,1.0,False,False,"強勢突破")
        self.assertGreaterEqual(s,0); self.assertLess(s,25)
    def test_support_short_df(self):
        df=pd.DataFrame({"Close":[100.0],"High":[101.0],"Low":[99.0]})
        v,tag=calculate_structural_support(df); self.assertEqual(v,95.0)
    def test_support_normal(self):
        n=80; df=pd.DataFrame({"Close":[100+i*0.1 for i in range(n)],
            "High":[101+i*0.1 for i in range(n)],"Low":[99+i*0.1 for i in range(n)]})
        v,tag=calculate_structural_support(df); self.assertGreater(v,0)
if __name__=='__main__': unittest.main()
