import os,sys,unittest,math,types
sys.path.insert(0,os.path.dirname(__file__))
def stub(name,**attrs):
 m=types.ModuleType(name)
 for k,v in attrs.items(): setattr(m,k,v)
 sys.modules[name]=m; return m
stub('feedflow'); stub('launches'); stub('minds',FEE_LOG_BY={})
stub('episode',AMOUNT=0.8,DT=0.02); stub('settings',clean=lambda s:s)
stub('prices',TOKENS=[],BY_SYMBOL={})
import market
class T(unittest.TestCase):
    def test_bad(self):
        out=market.zscores({'A':float('inf'),'B':'2','C':2.0},[{'A':1.0,'B':1.0,'C':1.0}])
        self.assertEqual(sorted(out['move']),['C'])
        self.assertTrue(math.isfinite(out['chop']))
        self.assertEqual(market.zscores({'A':2.0},['oops']),{'move':{},'chop':0.0})
        self.assertEqual(market.zscores(None,None),{'move':{},'chop':0.0})
    def test_good(self):
        out=market.zscores({'A':2.0},[{'A':1.0}])
        self.assertAlmostEqual(out['move']['A'],math.log(2)/market.VOL_FLY)
        self.assertAlmostEqual(out['chop'],math.log(2)/market.VOL_FLY)
if __name__=='__main__': unittest.main()
