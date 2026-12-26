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
        pf={'eth':10.0,'holdings':{'A':{'qty':float('nan')},'B':'x','C':{'qty':2},'D':{'qty':'3'}}}
        self.assertEqual(market.value(pf,{'A':5,'C':float('inf'),'D':5}),10.0)
        self.assertEqual(market.value({'eth':float('nan'),'holdings':{}},{}),0.0)
    def test_good(self):
        pf={'eth':10.0,'holdings':{'A':{'qty':2},'B':{'qty':1}}}
        self.assertEqual(market.value(pf,{'A':5,'B':3}),23.0)
if __name__=='__main__': unittest.main()
