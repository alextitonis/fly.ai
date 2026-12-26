import os,sys,unittest,math,types
sys.path.insert(0,os.path.dirname(__file__))
def stub(name,**attrs):
 m=types.ModuleType(name)
 for k,v in attrs.items(): setattr(m,k,v)
 sys.modules[name]=m; return m
stub('requests')
import launches,random
class T(unittest.TestCase):
    def coin(self,**kw):
        c={'pool_eth':1.0,'pool_tokens':1000.0,'price':0.001}; c.update(kw); return c
    def test_bad(self):
        for coin in (self.coin(pool_eth=float('nan')),self.coin(pool_tokens=float('inf')),self.coin(pool_eth=-1.0)):
            before=dict(coin)
            with self.assertRaises(ValueError): launches.buy(coin,0.1)
            with self.assertRaises(ValueError): launches.sell(coin,10.0)
            self.assertEqual(coin,before)
    def test_good(self):
        coin=self.coin(); out=launches.buy(coin,0.1)
        self.assertGreater(out,0); self.assertTrue(math.isfinite(coin['price']))
if __name__=='__main__': unittest.main()
