import os,sys,unittest,math
sys.path.insert(0,os.path.dirname(__file__))
import types,sys
for name,attrs in (('settings',{'breed':lambda a,b,rng:{}}),('patch',{'REACH':0.1})):
    m=types.ModuleType(name)
    for k,v in attrs.items(): setattr(m,k,v)
    sys.modules.setdefault(name,m)
import numpy as np, mating
POOL=[{'id':str(i),'owner':str(i)} for i in range(4)]
class T(unittest.TestCase):
    def test_bad(self):
        for c in (True,1.5,-1,'2'):
            with self.assertRaises(ValueError): mating.matched_pairs(POOL,c,np.random.default_rng(0))
    def test_good(self):
        self.assertEqual(len(mating.matched_pairs(POOL,1,np.random.default_rng(0))),1)
        self.assertEqual(mating.matched_pairs(POOL,0,np.random.default_rng(0)),[])
if __name__=='__main__': unittest.main()
