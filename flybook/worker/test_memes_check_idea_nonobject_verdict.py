import os,sys,unittest,math,types
sys.path.insert(0,os.path.dirname(__file__))
def stub(name,**attrs):
 m=types.ModuleType(name)
 for k,v in attrs.items(): setattr(m,k,v)
 sys.modules[name]=m; return m
stub('requests')
pil=stub('PIL'); pil.Image=stub('PIL.Image'); pil.ImageDraw=stub('PIL.ImageDraw'); pil.ImageFont=stub('PIL.ImageFont')
import memes
import json
class Resp:
    def __init__(self,content): self.content=content
    def json(self): return {'choices':[{'message':{'content':self.content}}]}
class T(unittest.TestCase):
    def check(self,content):
        os.environ['OPENROUTER_API_KEY']='test'
        memes.requests.post=lambda *a,**k: Resp(content)
        return memes.check_idea('beach party')
    def test_bad(self):
        for content in ('[]','"yes"','{"allow": "yes"}'):
            with self.assertRaises(memes.MemeError) as cm: self.check(content)
            self.assertEqual(cm.exception.status,400)
    def test_good(self):
        self.assertIsNone(self.check('{"allow": true}'))
if __name__=='__main__': unittest.main()
