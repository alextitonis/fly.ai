import os,sys,unittest,math,types
sys.path.insert(0,os.path.dirname(__file__))
def stub(name,**attrs):
 m=types.ModuleType(name)
 for k,v in attrs.items(): setattr(m,k,v)
 sys.modules[name]=m; return m
import random
import minds
class T(unittest.TestCase):
    def test_bad(self):
        m=minds.born('f',random.Random(1))
        for price in (float('nan'),float('inf'),0,-1,True):
            minds.open_trade(m,'ETH',price,'buy',{},[0.0])
        self.assertEqual(m['learned']['open'],[])
    def test_good(self):
        m=minds.born('f',random.Random(1)); minds.open_trade(m,'ETH',3000.0,'buy',{},[0.0])
        self.assertEqual(len(m['learned']['open']),1)
if __name__=='__main__': unittest.main()
