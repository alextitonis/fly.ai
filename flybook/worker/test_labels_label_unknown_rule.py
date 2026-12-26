import os,sys,unittest,math,types
sys.path.insert(0,os.path.dirname(__file__))
def stub(name,**attrs):
 m=types.ModuleType(name)
 for k,v in attrs.items(): setattr(m,k,v)
 sys.modules[name]=m; return m
import numpy as np
stub('actions',ActionReader=object); stub('calibrate',MODEL=None,git_sha=lambda:'x')
stub('episode',AMOUNT=0.8,Episodes=object,features=lambda x:x)
fb=stub('flybrain'); stub('flybrain.reservoir',Readout=object); fb.reservoir=sys.modules['flybrain.reservoir']
stub('patch',CHANNELS=['loom','target','bump'],WORD_OF={'loom':'threat','target':'mate','bump':'touch'},PatchRunner=object)
stub('readout',BATCH=12,THRESHOLD_MIN_READS=5,clean_set=None,evaluate=None,verdict=None)
stub('settings',PRESETS=[],breed=None,clean=lambda s:s); stub('tick',load_model=None)
import labels
D={'hit':np.array(['']),'peak':np.zeros((1,3)),'total':np.zeros((1,3))}
class T(unittest.TestCase):
    def test_bad(self):
        for rule in (('peaks',0.02),('total',-0.1),('peak',float('nan')),('total',float('inf'))):
            with self.assertRaises(ValueError): labels.label(D,rule)
    def test_good(self):
        self.assertEqual(list(labels.label(D,('peak',0.02))),['nothing'])
if __name__=='__main__': unittest.main()
