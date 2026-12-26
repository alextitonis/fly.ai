import os,sys,unittest,math,types
sys.path.insert(0,os.path.dirname(__file__))
def stub(name,**attrs):
 m=types.ModuleType(name)
 for k,v in attrs.items(): setattr(m,k,v)
 sys.modules[name]=m; return m
stub('settings',breed=lambda a,b,rng:{}); stub('patch',REACH=0.2)
import mating,random
class T(unittest.TestCase):
    def test_bad(self):
        pool={'a':{'id':'a','owner':'o1','patch_id':'p','x':0.0,'y':0.0},
              'n':{'id':'n','owner':'o2','patch_id':'p','x':float('nan'),'y':0.0},
              's':{'id':'s','owner':'o2','patch_id':'p','x':'0.1','y':0.0},
              'm':{'id':'m','patch_id':'p','x':0.05,'y':0.0},
              'g':{'id':'g','owner':'o2','patch_id':'p','x':0.1,'y':0.0}}
        pairs=mating.brain_pairs(['a'],pool)
        self.assertEqual([(x['id'],y['id']) for x,y in pairs],[('a','g')])
    def test_good(self):
        pool={'a':{'id':'a','owner':'o1','patch_id':'p','x':0.0,'y':0.0},
              'g':{'id':'g','owner':'o2','patch_id':'p','x':0.1,'y':0.0}}
        self.assertEqual(len(mating.brain_pairs(['a'],pool)),1)
if __name__=='__main__': unittest.main()
