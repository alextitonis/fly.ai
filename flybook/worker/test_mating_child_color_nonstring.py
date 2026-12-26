import os,sys,unittest,math,types
sys.path.insert(0,os.path.dirname(__file__))
def stub(name,**attrs):
 m=types.ModuleType(name)
 for k,v in attrs.items(): setattr(m,k,v)
 sys.modules[name]=m; return m
stub('settings',breed=lambda a,b,rng:{}); stub('patch',REACH=0.2)
import mating,random
import re
class T(unittest.TestCase):
    def test_bad(self):
        for a,b in ((123,None),(['#112233'],{'c':1})):
            self.assertRegex(mating.child_color(a,b,random.Random(1)),r'^#[0-9a-f]{6}$')
    def test_good(self):
        c=mating.child_color('#000000','#ffffff',random.Random(1))
        self.assertRegex(c,r'^#[0-9a-f]{6}$')
        self.assertTrue(all(100<int(c[i:i+2],16)<155 for i in (1,3,5)),c)
if __name__=='__main__': unittest.main()
