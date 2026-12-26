import os,sys,unittest,math,types
sys.path.insert(0,os.path.dirname(__file__))
def stub(name,**attrs):
 m=types.ModuleType(name)
 for k,v in attrs.items(): setattr(m,k,v)
 sys.modules[name]=m; return m
stub('requests')
import prices
class R:
    status_code=200
    def raise_for_status(self): pass
    def json(self): return self.data
class T(unittest.TestCase):
    def test_bad(self):
        eth=prices.BY_SYMBOL['ETH'][2]; fly=prices.BY_SYMBOL['FLYAI'][2]
        r=R(); r.data=[None,'x',{'baseToken':'no','priceUsd':'1'},
            {'baseToken':{'address':eth},'priceUsd':'inf','liquidity':{'usd':9}},
            {'baseToken':{'address':eth},'priceUsd':'3000','liquidity':'deep'},
            {'baseToken':{'address':fly},'priceUsd':'0.5','liquidity':{'usd':'lots'}}]
        prices.requests.get=lambda *a,**k: r
        self.assertEqual(prices._dexscreener([eth,fly],1),{'ETH':3000.0,'FLYAI':0.5})
if __name__=='__main__': unittest.main()
