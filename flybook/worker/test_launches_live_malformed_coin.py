import os,sys,unittest,math,types
sys.path.insert(0,os.path.dirname(__file__))
def stub(name,**attrs):
 m=types.ModuleType(name)
 for k,v in attrs.items(): setattr(m,k,v)
 sys.modules[name]=m; return m
stub('requests')
import launches,random
class T(unittest.TestCase):
    def test_bad(self):
        for coin in (None,'COIN',[],123):
            self.assertFalse(launches.live(coin))
    def test_good(self):
        self.assertTrue(launches.live({'kind':'fly'}))
        self.assertTrue(launches.live({'kind':'fly','status':'live'}))
        self.assertFalse(launches.live({'kind':'fly','status':'dead'}))
        self.assertFalse(launches.live({'kind':'real','status':'live'}))
if __name__=='__main__': unittest.main()
