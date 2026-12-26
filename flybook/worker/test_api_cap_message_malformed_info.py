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
        for info in (None,{},{'holder':'false'},{'holder':1}):
            self.assertIn('free accounts',api.cap_message(info),info)
    def test_good(self):
        self.assertIn('most per holder',api.cap_message({'holder':True}))
        self.assertIn('free accounts',api.cap_message({'holder':False}))
if __name__=='__main__': unittest.main()
