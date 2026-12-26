import os,sys,unittest,math,types
sys.path.insert(0,os.path.dirname(__file__))
def stub(name,**attrs):
 m=types.ModuleType(name)
 for k,v in attrs.items(): setattr(m,k,v)
 sys.modules[name]=m; return m
stub('episode',Episodes=object); stub('settings',clean=lambda s:s or {})
import actions
import numpy as np
class T(unittest.TestCase):
    def reader(self):
        r=actions.ActionReader.__new__(actions.ActionReader); r.mean=None; r.sd=None; return r
    def rest(self,**over):
        rest={a['key']:{'mean':1.0,'sd':2.0} for a in actions.ACTIONS}
        rest.update(over); return rest
    def test_bad(self):
        for rest in (self.rest(jumped={'mean':float('nan'),'sd':1.0}),
                     self.rest(buzzed={'mean':0.0,'sd':float('inf')}),
                     self.rest(turned={'mean':0.0}), {}):
            r=self.reader()
            with self.assertRaises(ValueError): r.use(rest)
            self.assertIsNone(r.mean)
    def test_good(self):
        r=self.reader(); r.use(self.rest())
        self.assertEqual(list(r.mean),[1.0]*len(actions.ACTIONS))
        self.assertEqual(list(r.sd),[2.0]*len(actions.ACTIONS))
if __name__=='__main__': unittest.main()
