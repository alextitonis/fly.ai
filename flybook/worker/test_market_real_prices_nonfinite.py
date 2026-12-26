import os,sys,unittest,math,types
sys.path.insert(0,os.path.dirname(__file__))
def stub(name,**attrs):
 m=types.ModuleType(name)
 for k,v in attrs.items(): setattr(m,k,v)
 sys.modules[name]=m; return m
stub('feedflow'); stub('launches'); stub('minds',FEE_LOG_BY={})
stub('episode',AMOUNT=0.8,DT=0.02); stub('settings',clean=lambda s:s)
stub('prices',TOKENS=[('ETH','Ether','0x'+'0'*40,'major'),('FLYAI','fly','0x'+'1'*40,'meme')],BY_SYMBOL={'ETH':('ETH','Ether','0x'+'0'*40,'major'),'FLYAI':('FLYAI','fly','0x'+'1'*40,'meme')})
import market
class T(unittest.TestCase):
    def test_bad(self):
        coins=[{'symbol':'ETH','price':3000.0},{'symbol':'FLYAI','price':0.5}]
        out,events=market.real_prices(coins,{'ETH':float('inf'),'FLYAI':True})
        self.assertEqual({c['symbol']:c['price'] for c in out},{'ETH':3000.0,'FLYAI':0.5})
        self.assertEqual(events,[])
    def test_good(self):
        out,_=market.real_prices([{'symbol':'ETH','price':3000.0}],{'ETH':3100.0})
        self.assertEqual(out[0]['price'],3100.0)
if __name__=='__main__': unittest.main()
