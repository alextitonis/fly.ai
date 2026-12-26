import os,sys,unittest,math,types
sys.path.insert(0,os.path.dirname(__file__))
def stub(name,**attrs):
 m=types.ModuleType(name)
 for k,v in attrs.items(): setattr(m,k,v)
 sys.modules[name]=m; return m
import settings
class T(unittest.TestCase):
    def test_bad(self):
        for raw in ('x',[1],{'sense':{'eyes':2.0}},{1:{}}):
            with self.assertRaises(ValueError): settings.clean(raw,strict=True)
    def test_good(self):
        self.assertEqual(settings.clean({'senses':{'eyes':2.0}},strict=True)['senses'],{'eyes':2.0})
        self.assertEqual(settings.clean({'sense':{'eyes':2.0}})['senses'],{})
if __name__=='__main__': unittest.main()
