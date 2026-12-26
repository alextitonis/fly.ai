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
        for vols in ({'NEWCOIN':float('inf')},{'NEWCOIN':'fast'},{'NEWCOIN':float('nan')}):
            self.assertEqual(market.vol_of('NEWCOIN',vols),market.VOL_FLY_NEW)
    def test_good(self):
        self.assertEqual(market.vol_of('NEWCOIN',{'NEWCOIN':0.5}),0.5)
        self.assertEqual(market.vol_of('NEWCOIN',{}),market.VOL_FLY_NEW)
        self.assertEqual(market.vol_of('NEWCOIN'),market.VOL_FLY)
if __name__=='__main__': unittest.main()
