import os,sys,unittest,math,types
sys.path.insert(0,os.path.dirname(__file__))
def stub(name,**attrs):
 m=types.ModuleType(name)
 for k,v in attrs.items(): setattr(m,k,v)
 sys.modules[name]=m; return m
os.environ.setdefault('SUPABASE_URL','https://example.invalid')
os.environ.setdefault('SUPABASE_SERVICE_ROLE_KEY','test')
class Sess: pass
stub('requests',Session=Sess); stub('chain',MIN_TOKENS=1000); stub('memes'); stub('merch'); stub('minds')
stub('settings',FREE_FLIES=1); stub('duels',KINDS=('quickdraw','stare'))
import api
class T(unittest.TestCase):
    def test_bad(self):
        self.assertEqual(api.made_count(None),0)
        self.assertEqual(api.made_count({}),0)
        self.assertEqual(api.made_count({'flies':'abc'}),0)
        self.assertEqual(api.made_count({'flies':[None,'x',{}]}),1)
    def test_good(self):
        info={'flies':[{},{'auto_born':True},{'gift':True},{'auto_born':False}]}
        self.assertEqual(api.made_count(info),2)
if __name__=='__main__': unittest.main()
