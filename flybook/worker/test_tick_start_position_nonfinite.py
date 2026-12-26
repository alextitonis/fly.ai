import os,sys,unittest,math,types
sys.path.insert(0,os.path.dirname(__file__))
def stub(name,**attrs):
 m=types.ModuleType(name)
 for k,v in attrs.items(): setattr(m,k,v)
 sys.modules[name]=m; return m
stub('requests'); stub('chain'); stub('launches'); stub('market'); stub('minds')
stub('settings',FREE_FLIES=1)
stub('actions',ACTIONS=[{'key':'jumped'}],MIN_EXTRA=3.0,PROFILE_SAMPLES=12,Z_MIN=3.0,ActionReader=object,profile_key=lambda s:'')
stub('patch',CHANNELS=[],REACH=0.2,SOCIAL_MIN=0.02,TRACE_GROUPS=[],WORD_OF={},PatchRunner=object)
stub('duels'); stub('mating')
from pathlib import Path
stub('calibrate',MODEL=Path('/tmp'),git_sha=lambda:'x')
stub('episode',CONFIG={},HERE=Path('/tmp'),Episodes=object,features=lambda x:x)
fb=stub('flybrain',__version__='0'); stub('flybrain.reservoir',Readout=object); fb.reservoir=sys.modules['flybrain.reservoir']
import tick
import uuid
FID=str(uuid.uuid4())
class T(unittest.TestCase):
    def test_bad(self):
        for fly in ({'id':FID,'x':float('nan'),'y':0.5},{'id':FID,'x':0.5,'y':float('inf')},
                    {'id':FID,'x':0.5,'y':0.5,'heading':float('nan')},{'id':FID,'x':'east','y':0.5}):
            pos=tick.start_position(fly)
            self.assertTrue(all(math.isfinite(v) for v in pos),fly)
            self.assertTrue(0.3<=pos[0]<=0.7 and 0.3<=pos[1]<=0.7,fly)
    def test_good(self):
        self.assertEqual(tick.start_position({'id':FID,'x':0.4,'y':0.6,'heading':1.0}),[0.4,0.6,1.0])
if __name__=='__main__': unittest.main()
