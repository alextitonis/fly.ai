import os,sys,unittest,math,types
sys.path.insert(0,os.path.dirname(__file__))
def stub(name,**attrs):
 m=types.ModuleType(name)
 for k,v in attrs.items(): setattr(m,k,v)
 sys.modules[name]=m; return m
stub('requests')
pil=stub('PIL'); pil.Image=stub('PIL.Image'); pil.ImageDraw=stub('PIL.ImageDraw'); pil.ImageFont=stub('PIL.ImageFont')
import memes
class T(unittest.TestCase):
    def test_bad(self):
        for items,pid,salt in (([],1,0),(['a'],1.5,0),(['a'],True,0),(['a'],1,'x')):
            with self.assertRaises(ValueError): memes.pick(items,pid,salt)
    def test_good(self):
        self.assertIn(memes.pick(['a','b','c'],42),['a','b','c'])
        self.assertEqual(memes.pick(['only'],7,2),'only')
if __name__=='__main__': unittest.main()
