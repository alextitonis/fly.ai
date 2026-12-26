import os,sys,unittest,math,types
sys.path.insert(0,os.path.dirname(__file__))
def stub(name,**attrs):
 m=types.ModuleType(name)
 for k,v in attrs.items(): setattr(m,k,v)
 sys.modules[name]=m; return m
stub('requests')
pil=stub('PIL'); stub('PIL.Image'); stub('PIL.ImageDraw'); stub('PIL.ImageFont')
pil.Image=sys.modules['PIL.Image']; pil.ImageDraw=sys.modules['PIL.ImageDraw']; pil.ImageFont=sys.modules['PIL.ImageFont']
import memes
class T(unittest.TestCase):
    def test_bad(self):
        post={'word':'nothing','kind':'sense','truth':'nothing','id':1,'cause':'loom',
              'actions':[None,'jumped',{'z':9},{'key':'jumped','z':'high'},{'key':'groomed','z':2}]}
        self.assertEqual(memes.texts(post,None)[0],'*groomed*')
    def test_good(self):
        post={'word':'nothing','kind':'sense','truth':'nothing','id':1,'actions':[{'key':'jumped','z':5}]}
        self.assertEqual(memes.texts(post,None)[0],'*jumped*')
if __name__=='__main__': unittest.main()
