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
        for key in ('bogus',None,['degen']):
            name=launches.coin_name(key,random.Random(1),set())
            self.assertEqual(len(name.split()),2,name)
    def test_good(self):
        self.assertEqual(len(launches.coin_name('degen',random.Random(1),set()).split()),2)
if __name__=='__main__': unittest.main()
