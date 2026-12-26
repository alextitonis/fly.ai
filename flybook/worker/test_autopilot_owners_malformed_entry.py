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
        out=autopilot.owners([None,'x',42,{'owner':W,'settings':'yes'},
            {'owner':'0x'+'z'*40,'settings':{'missions':True}},
            {'owner':'0x'+'b'*40,'settings':{'flybook':'yes'}},
            {'owner':W,'settings':{'missions':True}}])
        self.assertEqual(list(out),[W]); self.assertTrue(out[W].missions)
    def test_good(self):
        out=autopilot.owners([{'owner':W.upper().replace('0X','0x'),'settings':{'flybook':{'duels':True}}}])
        self.assertTrue(out[W].duels)
if __name__=='__main__': unittest.main()
