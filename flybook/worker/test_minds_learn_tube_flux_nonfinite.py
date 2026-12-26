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
        m=minds.born('f',random.Random(1)); m['tubes']={'ETH':1.0,'FLYAI':1.0}
        minds.learn(m,{},{'ETH':float('nan'),'FLYAI':float('inf')},{'tubes':True})
        self.assertLess(m['tubes']['ETH'],1.0); self.assertLess(m['tubes']['FLYAI'],1.0)
    def test_good(self):
        m=minds.born('f',random.Random(1)); m['tubes']={'ETH':1.0}
        minds.learn(m,{},{'ETH':0.01},{'tubes':True})
        self.assertGreater(m['tubes']['ETH'],0.9)
if __name__=='__main__': unittest.main()
