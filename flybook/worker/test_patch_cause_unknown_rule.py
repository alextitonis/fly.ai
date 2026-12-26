import os,sys,unittest,math,types
sys.path.insert(0,os.path.dirname(__file__))
def stub(name,**attrs):
 m=types.ModuleType(name)
 for k,v in attrs.items(): setattr(m,k,v)
 sys.modules[name]=m; return m
import numpy as np
stub('actions',ActionReader=object); stub('episode',AMOUNT=0.8,DT=0.02,Episodes=object); stub('settings',clean=lambda s:s)
import patch
def runner():
    r=patch.PatchRunner.__new__(patch.PatchRunner); r.eps=types.SimpleNamespace(stim=50); return r
RES={'peak':np.zeros((1,3)),'social':np.zeros((1,3)),'source':np.zeros((1,3,1))}
class T(unittest.TestCase):
    def test_bad(self):
        for rule in ({'kind':'peaks','threshold':0.02},{'kind':'total','threshold':-1},{'kind':'peak','threshold':float('nan')}):
            with self.assertRaises(ValueError): runner().cause(RES,0,rule)
    def test_good(self):
        self.assertIsNone(runner().cause(RES,0))
if __name__=='__main__': unittest.main()
