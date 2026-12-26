import os,sys,unittest,math,types
sys.path.insert(0,os.path.dirname(__file__))
def stub(name,**attrs):
 m=types.ModuleType(name)
 for k,v in attrs.items(): setattr(m,k,v)
 sys.modules[name]=m; return m
stub('requests')
import chain
class T(unittest.TestCase):
    def test_bad(self):
        for v in (float('inf'),float('nan'),'100',None,True,-5):
            self.assertEqual(chain.tokens(v),0.0,v)
    def test_good(self):
        self.assertEqual(chain.tokens(0),0.0)
        self.assertEqual(chain.tokens(10**chain.DECIMALS),1.0)
        self.assertEqual(chain.tokens(25*10**(chain.DECIMALS-1)),2.5)
if __name__=='__main__': unittest.main()
