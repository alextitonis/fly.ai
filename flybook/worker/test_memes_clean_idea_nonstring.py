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
        for idea in (123,['party'],{'x':1},True):
            with self.assertRaises(memes.MemeError) as cm: memes.clean_idea(idea)
            self.assertEqual(cm.exception.status,400)
    def test_good(self):
        self.assertEqual(memes.clean_idea('  beach   party '),'beach party')
        self.assertIsNone(memes.clean_idea(''))
        self.assertIsNone(memes.clean_idea(None))
if __name__=='__main__': unittest.main()
