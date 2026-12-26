import os,sys,unittest,math,types
sys.path.insert(0,os.path.dirname(__file__))
def stub(name,**attrs):
 m=types.ModuleType(name)
 for k,v in attrs.items(): setattr(m,k,v)
 sys.modules[name]=m; return m
stub('requests')
import prices
class T(unittest.TestCase):
    def test_bad(self):
        self.assertEqual(prices._ttl('DELISTED'),prices.GECKO_TTL)
        self.assertEqual(prices._ttl(None),prices.GECKO_TTL)
    def test_good(self):
        self.assertEqual(prices._ttl('USDG'),prices.STABLE_TTL)
        self.assertEqual(prices._ttl('ETH'),prices.GECKO_TTL)
if __name__=='__main__': unittest.main()
