import os,sys,unittest,math,types
sys.path.insert(0,os.path.dirname(__file__))
def stub(name,**attrs):
 m=types.ModuleType(name)
 for k,v in attrs.items(): setattr(m,k,v)
 sys.modules[name]=m; return m
import minds,random
class T(unittest.TestCase):
    def test_bad(self):
        for mind in ({'tubes':{'A':'thick'}},{'tubes':{'A':float('nan')}},{'tubes':{'A':float('inf')}}, {'tubes':'x'}, {}):
            self.assertEqual(minds.tube(mind,'A'),1.0)
    def test_good(self):
        self.assertEqual(minds.tube({'tubes':{'A':2.5}},'A'),2.5)
        self.assertEqual(minds.tube({'tubes':{}},'A'),1.0)
if __name__=='__main__': unittest.main()
