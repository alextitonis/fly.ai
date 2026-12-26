import os,sys,unittest,math,types
sys.path.insert(0,os.path.dirname(__file__))
def stub(name,**attrs):
 m=types.ModuleType(name)
 for k,v in attrs.items(): setattr(m,k,v)
 sys.modules[name]=m; return m
stub('requests')
import prices
class T(unittest.TestCase):
    def test_bad(self):
        for addrs in ('0xabc',None,[123],['0x1',None]):
            with self.assertRaises(ValueError): prices._batches(addrs)
    def test_good(self):
        addrs=[f'0x{i}' for i in range(31)]
        batches=prices._batches(addrs)
        self.assertEqual([len(b) for b in batches],[30,1])
        self.assertEqual(prices._batches([]),[])
if __name__=='__main__': unittest.main()
