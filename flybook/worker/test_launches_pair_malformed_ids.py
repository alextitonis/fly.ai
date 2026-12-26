import os,sys,unittest,math,types
sys.path.insert(0,os.path.dirname(__file__))
def stub(name,**attrs):
 m=types.ModuleType(name)
 for k,v in attrs.items(): setattr(m,k,v)
 sys.modules[name]=m; return m
stub('requests')
import launches
class T(unittest.TestCase):
    def test_bad(self):
        for a,b in ((None,'b'),(1,'b'),('','b'),('a','a')):
            with self.assertRaises(ValueError): launches.pair(a,b)
    def test_good(self):
        self.assertEqual(launches.pair('b','a'),('a','b'))
        self.assertEqual(launches.pair('a','b'),('a','b'))
if __name__=='__main__': unittest.main()
