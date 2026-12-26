import os,sys,unittest,math,types
sys.path.insert(0,os.path.dirname(__file__))
def stub(name,**attrs):
 m=types.ModuleType(name)
 for k,v in attrs.items(): setattr(m,k,v)
 sys.modules[name]=m; return m
import os
os.environ['SUPABASE_URL']='https://example.invalid'; os.environ['SUPABASE_SERVICE_ROLE_KEY']='test'
class Sess:
    def head(self,*a,**k): raise AssertionError('stubbed in test')
stub('requests',Session=Sess)
stub('chain',MIN_TOKENS=1,DECIMALS=18,balance_of=lambda w:0,is_holder=lambda b:False,tokens=lambda b:0.0)
stub('memes'); stub('merch'); stub('minds')
stub('settings',FREE_FLIES=1,clean=lambda s,strict=False:{},breed=None)
sys.modules['settings'].__name__='settings'
stub('duels',KINDS=('quickdraw',))
import api
class R:
    ok=True; status_code=200
    def __init__(self,cr): self.headers={'Content-Range':cr}
class T(unittest.TestCase):
    def test_bad(self):
        for cr in ('*/*','0-0/*','junk'):
            api.HTTP.head=lambda *a,**k: R(cr)
            with self.assertRaises(api.ApiError): api.count('likes')
            with self.assertRaises(api.ApiError): api.count_likes(1)
    def test_good(self):
        api.HTTP.head=lambda *a,**k: R('0-2/3')
        self.assertEqual(api.count('likes'),3)
if __name__=='__main__': unittest.main()
