import os,sys,unittest,math
sys.path.insert(0,os.path.dirname(__file__))
import types,sys
sys.modules.setdefault('requests',types.ModuleType('requests'))
import launches
def coin(): return {'pool_eth':10.0,'pool_tokens':1000.0,'price':0.01}
class T(unittest.TestCase):
    def test_bad(self):
        for fn in (launches.buy,launches.sell,launches.quote_sell):
            for v in (float('nan'),float('inf'),True,'1'):
                c=coin()
                with self.assertRaises(ValueError): fn(c,v)
                self.assertEqual(c,coin())
    def test_good(self):
        self.assertGreater(launches.buy(coin(),1.0),0)
if __name__=='__main__': unittest.main()
