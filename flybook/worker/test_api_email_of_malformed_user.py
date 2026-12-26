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
        for user in (None,'user',[],{'email':123,'email_confirmed_at':'t'},
                     {'email':'a@b.c'},{'email':'','email_confirmed_at':'t'}):
            self.assertIsNone(api.email_of(user),user)
    def test_good(self):
        self.assertEqual(api.email_of({'email':'a@b.c','email_confirmed_at':'t'}),'a@b.c')
if __name__=='__main__': unittest.main()
