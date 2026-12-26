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
    def setUp(self): api.rest=lambda *a,**k: [{'code':'ABCD1234'}]
    def test_bad(self):
        for v in (12345678,True,['ABCD1234'],{'code':'ABCD1234'}):
            with self.assertRaises(api.ApiError) as cm: api.claim_code(v)
            self.assertEqual(cm.exception.status,404)
    def test_good(self):
        self.assertIsNone(api.claim_code(None)); self.assertIsNone(api.claim_code(''))
        self.assertEqual(api.claim_code(' abcd-1234 '),'ABCD1234')
if __name__=='__main__': unittest.main()
