import os,sys,unittest,math,types
sys.path.insert(0,os.path.dirname(__file__))
def stub(name,**attrs):
 m=types.ModuleType(name)
 for k,v in attrs.items(): setattr(m,k,v)
 sys.modules[name]=m; return m
stub('episode',DT=0.02); stub('patch',FRAME_EVERY=1,PatchRunner=object)
import duels
class T(unittest.TestCase):
    def test_bad(self):
        runner=types.SimpleNamespace(eps=types.SimpleNamespace(max_batch=4))
        out=duels.run_duels(runner,[None,'x',{'id':1},{'id':2,'a_fly':'a','b_fly':'b'}],{'a':'no','b':{'id':'b'}},1)
        self.assertEqual([(o['id'],o['status']) for o in out],[(1,'cancelled'),(2,'cancelled')])
    def test_good(self):
        runner=types.SimpleNamespace(eps=types.SimpleNamespace(max_batch=4))
        self.assertEqual(duels.run_duels(runner,[],{},1),[])
if __name__=='__main__': unittest.main()
