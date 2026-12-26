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
        r=R(); r.data={'data':[None,{'attributes':'no'},
            {'attributes':{'address':eth,'price_usd':'inf'}},
            {'attributes':{'address':fly,'price_usd':'0.25'}}]}
        prices.requests.get=lambda *a,**k: r
        prices._gecko_cache.clear()
        self.assertEqual(prices._gecko(1,['ETH','FLYAI']),{'FLYAI':0.25})
        self.assertNotIn('ETH',prices._gecko_cache)
if __name__=='__main__': unittest.main()
