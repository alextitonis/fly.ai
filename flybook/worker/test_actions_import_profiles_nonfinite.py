import os,sys,unittest,math,types
sys.path.insert(0,os.path.dirname(__file__))
def stub(name,**attrs):
 m=types.ModuleType(name)
 for k,v in attrs.items(): setattr(m,k,v)
 sys.modules[name]=m; return m
stub('episode',Episodes=object); stub('settings',clean=lambda s: s)
import actions
class T(unittest.TestCase):
    def test_bad(self):
        r=actions.ActionReader.__new__(actions.ActionReader); r.own={}
        w=len(actions.ACTIONS)+2
        n=r.import_profiles({'nan':{'mean':[float('nan')]*w,'sd':[1]*w},
                             'inf':{'mean':[0]*w,'sd':[float('inf')]*w},
                             'ok':{'mean':[0]*w,'sd':[1]*w}})
        self.assertEqual((n,list(r.own)),(1,['ok']))
if __name__=='__main__': unittest.main()
