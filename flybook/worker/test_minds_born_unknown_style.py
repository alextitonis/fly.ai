import os,sys,unittest,math,types
sys.path.insert(0,os.path.dirname(__file__))
def stub(name,**attrs):
 m=types.ModuleType(name)
 for k,v in attrs.items(): setattr(m,k,v)
 sys.modules[name]=m; return m
import minds,random
class T(unittest.TestCase):
    def test_bad(self):
        for style in ('bogus','ALL',123,['all']):
            self.assertIn(minds.born('f1',random.Random(1),style)['inherit'],minds.STYLES)
    def test_good(self):
        self.assertEqual(minds.born('f1',random.Random(1),'partial')['inherit'],'partial')
        self.assertIn(minds.born('f1',random.Random(1))['inherit'],minds.STYLES)
if __name__=='__main__': unittest.main()
