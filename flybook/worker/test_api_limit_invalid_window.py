import os,sys,unittest,math,types
sys.path.insert(0,os.path.dirname(__file__))
def stub(name,**attrs):
 m=types.ModuleType(name)
 for k,v in attrs.items(): setattr(m,k,v)
 sys.modules[name]=m; return m
os.environ.setdefault('SUPABASE_URL','https://example.invalid')
os.environ.setdefault('SUPABASE_SERVICE_ROLE_KEY','test')
class Sess: pass
stub('requests',Session=Sess); stub('chain'); stub('memes'); stub('merch'); stub('minds')
stub('settings',FREE_FLIES=1); stub('duels',KINDS=('quickdraw','stare'))
import api
class T(unittest.TestCase):
    def test_bad(self):
        for n,window in ((0,60),(-1,60),(True,60),(5,0),(5,-60),(5,float('nan')),(5,float('inf'))):
            with self.assertRaises(ValueError): api.limit('k-bad',n,window)
    def test_good(self):
        api.limit('k-good',2,60); api.limit('k-good',2,60)
        with self.assertRaises(api.ApiError) as cm: api.limit('k-good',2,60)
        self.assertEqual(cm.exception.status,429)
if __name__=='__main__': unittest.main()
