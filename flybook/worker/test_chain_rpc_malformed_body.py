import os,sys,unittest,math,types
sys.path.insert(0,os.path.dirname(__file__))
def stub(name,**attrs):
 m=types.ModuleType(name)
 for k,v in attrs.items(): setattr(m,k,v)
 sys.modules[name]=m; return m
stub('requests')
import chain
class T(unittest.TestCase):
    def test_bad(self):
        for body in ([],'oops',{}, {'id':1}):
            chain._post=lambda payload,timeout=15,b=body: b
            with self.assertRaises(RuntimeError): chain.rpc('eth_blockNumber',[])
    def test_good(self):
        chain._post=lambda payload,timeout=15: {'result':'0x1'}
        self.assertEqual(chain.rpc('eth_blockNumber',[]),'0x1')
        chain._post=lambda payload,timeout=15: {'result':None}
        self.assertIsNone(chain.rpc('eth_getTransactionReceipt',['0x0']))
if __name__=='__main__': unittest.main()
