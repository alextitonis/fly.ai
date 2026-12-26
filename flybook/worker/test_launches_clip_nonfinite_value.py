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
        for x in (float('nan'),float('inf'),float('-inf'),'high',None,True):
            self.assertEqual(launches.clip(x,0.0,1.0),0.0,x)
        for lo,hi in ((1.0,0.0),(float('nan'),1.0),(0.0,'x')):
            with self.assertRaises(ValueError): launches.clip(0.5,lo,hi)
    def test_good(self):
        self.assertEqual(launches.clip(0.5,0.0,1.0),0.5)
        self.assertEqual(launches.clip(-2,0.0,1.0),0.0)
        self.assertEqual(launches.clip(2,0.0,1.0),1.0)
if __name__=='__main__': unittest.main()
