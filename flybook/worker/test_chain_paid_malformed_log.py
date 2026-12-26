import os,sys,unittest,math,types
sys.path.insert(0,os.path.dirname(__file__))
def stub(name,**attrs):
 m=types.ModuleType(name)
 for k,v in attrs.items(): setattr(m,k,v)
 sys.modules[name]=m; return m
class ReqErr(Exception): pass
stub('requests',post=None,HTTPError=ReqErr,RequestException=ReqErr)
import chain
S='0x'+'1'*40; T2='0x'+'2'*40
def topic(addr): return '0x'+'0'*24+addr[2:]
class T(unittest.TestCase):
    def test_bad(self):
        receipt={'status':'0x1','blockNumber':'0x10','logs':[None,{'address':5,'topics':[1,2,3]},
            {'address':chain.TOKEN,'topics':[chain.TRANSFER_TOPIC,topic(S),topic(T2)],'data':'0x64'}]}
        chain.rpc=lambda m,p,timeout=15: receipt if 'Receipt' in m else {'timestamp':'0x20'}
        self.assertEqual(chain.paid('0x'+'a'*64,S,T2),(100,32))
        with self.assertRaises(ValueError): chain.paid('0x'+'a'*64,'nope',T2)
if __name__=='__main__': unittest.main()
