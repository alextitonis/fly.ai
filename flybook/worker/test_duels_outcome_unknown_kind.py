import os,sys,unittest,math
sys.path.insert(0,os.path.dirname(__file__))
import types,sys
for name,attrs in (('episode',{'DT':0.02}),('patch',{'FRAME_EVERY':1,'PatchRunner':object})):
    m=types.ModuleType(name)
    for k,v in attrs.items(): setattr(m,k,v)
    sys.modules.setdefault(name,m)
import duels
class T(unittest.TestCase):
    def test_bad(self):
        for args in (('quickdrw',3,5),('quickdraw',-1,5),('stare',True,5),('stare',1.5,5)):
            with self.assertRaises(ValueError): duels.outcome(*args)
    def test_good(self):
        self.assertEqual(duels.outcome('quickdraw',3,5),1.0)
        self.assertEqual(duels.outcome('stare',3,5),0.0)
        self.assertEqual(duels.outcome('stare',None,None),0.5)
if __name__=='__main__': unittest.main()
