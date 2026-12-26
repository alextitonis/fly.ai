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
        mind={'launch':{'urge':float('nan'),'coins':'COIN','rounds':'3','last_round':'x'},'traits':'x'}
        launches.grow_urge({},mind,set(),float('inf'))
        st=mind['launch']
        self.assertTrue(math.isfinite(st['urge']) and st['urge']<1.0,st)
        self.assertEqual((st['coins'],st['rounds'],st['last_round']),([],1,None))
        mind2={'launch':'oops'}
        self.assertEqual(launches.launch_state(mind2)['urge'],0.0)
    def test_good(self):
        mind={'traits':{'risk':0.25}}
        launches.grow_urge({},mind,{'buzzed'},0.5)
        self.assertEqual(mind['launch']['rounds'],1)
        self.assertGreater(mind['launch']['urge'],0.0)
if __name__=='__main__': unittest.main()
