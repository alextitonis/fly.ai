import os,sys,unittest,math,types
sys.path.insert(0,os.path.dirname(__file__))
def stub(name,**attrs):
 m=types.ModuleType(name)
 for k,v in attrs.items(): setattr(m,k,v)
 sys.modules[name]=m; return m
stub('episode',DT=0.02); stub('patch',FRAME_EVERY=1,PatchRunner=object)
import duels
class T(unittest.TestCase):
    def test_bad(self):
        for a,b in ((float('nan'),1000),(1000,float('inf')),('1000',1000),(True,1000)):
            with self.assertRaises(ValueError): duels.elo_delta(a,b,1.0)
    def test_good(self):
        self.assertEqual(duels.elo_delta(1000,1000,1.0),16)
        self.assertEqual(duels.elo_delta(1000,1000,0.5),0)
if __name__=='__main__': unittest.main()
