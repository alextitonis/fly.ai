import os,sys,unittest,math,types
sys.path.insert(0,os.path.dirname(__file__))
def stub(name,**attrs):
 m=types.ModuleType(name)
 for k,v in attrs.items(): setattr(m,k,v)
 sys.modules[name]=m; return m
stub('requests'); stub('chain'); stub('launches'); stub('market'); stub('minds')
stub('settings',FREE_FLIES=1)
stub('actions',ACTIONS=[],MIN_EXTRA=0,PROFILE_SAMPLES=0,Z_MIN=0,ActionReader=object,profile_key=lambda s:'')
stub('patch',CHANNELS=(),REACH=0.2,SOCIAL_MIN=0,TRACE_GROUPS=(),WORD_OF={},PatchRunner=object)
stub('duels'); stub('mating'); stub('calibrate',MODEL=None,git_sha=lambda:'')
stub('episode',CONFIG={},HERE=None,Episodes=object,features=lambda c:c)
fb=stub('flybrain',__version__='test'); fb.reservoir=stub('flybrain.reservoir',Readout=object)
import tick
class T(unittest.TestCase):
    def flies(self): return [{'id':str(i),'patch_id':'p'+str(i%2)} for i in range(5)]
    def test_bad(self):
        for size in (0,-1,1.5,True,'3',None):
            with self.assertRaises(ValueError): tick.patch_batches(self.flies(),size)
        batches=tick.patch_batches([None,'x',{'id':'a'},{'id':'b','patch_id':'p'}],10)
        self.assertEqual([[f['id'] for f in b] for b in batches],[['b']])
    def test_good(self):
        batches=tick.patch_batches(self.flies(),2)
        self.assertEqual(sorted(f['id'] for b in batches for f in b),['0','1','2','3','4'])
        self.assertTrue(all(len(b)<=2 for b in batches))
if __name__=='__main__': unittest.main()
