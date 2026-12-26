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
        for v in (123,None,['#123456'],'#1234567','#12345','##123456',''):
            self.assertEqual(memes.color_name(v),'red',v)
    def test_good(self):
        self.assertEqual(memes.color_name('#e0342c'),'red')
        self.assertIn(memes.color_name('3ddc84'),memes.PALETTE)
        self.assertEqual(memes.color_name('#3ddc84'),'green')
if __name__=='__main__': unittest.main()
