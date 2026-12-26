import os,sys,unittest,math,types
sys.path.insert(0,os.path.dirname(__file__))
def stub(name,**attrs):
 m=types.ModuleType(name)
 for k,v in attrs.items(): setattr(m,k,v)
 sys.modules[name]=m; return m
stub('requests',Session=object)
import autopilot
W='0x'+'a'*40
class T(unittest.TestCase):
    def test_bad(self):
        self.assertEqual(autopilot.owners([{'owner':W,'settings':{'missions':'false','duels':'no','breed':1}}]),{})
    def test_good(self):
        out=autopilot.owners([{'owner':W,'settings':{'missions':True}}])
        self.assertTrue(out[W].missions); self.assertFalse(out[W].duels)
if __name__=='__main__': unittest.main()
