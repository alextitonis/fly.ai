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
        for v in (float('inf'),float('nan'),'1',None,True,-5):
            self.assertFalse(chain.is_holder(v),v)
    def test_good(self):
        self.assertTrue(chain.is_holder(chain.MIN_WEI))
        self.assertFalse(chain.is_holder(chain.MIN_WEI-1))
if __name__=='__main__': unittest.main()
