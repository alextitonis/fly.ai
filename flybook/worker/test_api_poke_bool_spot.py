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
class T(unittest.TestCase):
    def test_bad(self):
        api.rest=lambda *a,**k: [{'id':'p'}]
        api.player=lambda u,w: 'x'
        for body in ({'patch_id':'p','stimulus':'wind','x':True,'y':0.5},
                     {'patch_id':'p','stimulus':'wind','x':'0.5','y':0.5}):
            with self.assertRaises(api.ApiError) as cm: api.poke({'id':'u'},None,body)
            self.assertEqual(cm.exception.status,400)
if __name__=='__main__': unittest.main()
