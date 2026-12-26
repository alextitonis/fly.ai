import os,sys,unittest,math,types
sys.path.insert(0,os.path.dirname(__file__))
def stub(name,**attrs):
 m=types.ModuleType(name)
 for k,v in attrs.items(): setattr(m,k,v)
 sys.modules[name]=m; return m
stub('requests')
import launches
class T(unittest.TestCase):
    def test_bad(self):
        for coin in (None,{},{'pool_eth':float('inf'),'pool_tokens':10},
                     {'pool_eth':1,'pool_tokens':-5},{'pool_eth':'1','pool_tokens':10},
                     {'pool_eth':float('nan'),'pool_tokens':10}):
            self.assertEqual(launches.pool_price(coin),1e-18,coin)
    def test_good(self):
        self.assertEqual(launches.pool_price({'pool_eth':2.0,'pool_tokens':10.0}),0.2)
        self.assertEqual(launches.pool_price({'pool_eth':0.0,'pool_tokens':10.0}),1e-18)
if __name__=='__main__': unittest.main()
