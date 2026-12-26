import os,sys,unittest,math,types
sys.path.insert(0,os.path.dirname(__file__))
def stub(name,**attrs):
 m=types.ModuleType(name)
 for k,v in attrs.items(): setattr(m,k,v)
 sys.modules[name]=m; return m
stub('episode',DT=0.02); stub('patch',FRAME_EVERY=1,PatchRunner=object)
import duels
import numpy as np
class T(unittest.TestCase):
    def test_bad(self):
        flies=[None,'x',{'elo':900},{'id':'a','elo':'high'},{'id':'b','elo':float('nan')},{'id':'a','elo':1000}]
        pairs=duels.matchmake(flies,5,np.random.default_rng(1))
        self.assertEqual(len(pairs),1); self.assertEqual({pairs[0][0]['id'],pairs[0][1]['id']},{'a','b'})
    def test_good(self):
        flies=[{'id':c,'elo':1000+i} for i,c in enumerate('abcd')]
        pairs=duels.matchmake(flies,1,np.random.default_rng(2))
        self.assertEqual(len(pairs),1); self.assertNotEqual(pairs[0][0]['id'],pairs[0][1]['id'])
if __name__=='__main__': unittest.main()
