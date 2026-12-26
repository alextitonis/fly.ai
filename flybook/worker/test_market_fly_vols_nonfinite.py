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
        hist=[{'COIN':float('inf')}] + [{'COIN':100.0+i} for i in range(8)]
        vols=market.fly_vols(hist)
        self.assertTrue(all(math.isfinite(v) for v in vols.values()),vols)
    def test_good(self):
        hist=[{'COIN':100.0+i} for i in range(8)]
        self.assertIn('COIN',market.fly_vols(hist))
if __name__=='__main__': unittest.main()
