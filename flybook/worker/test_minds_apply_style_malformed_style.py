import os,sys,unittest,math,types
sys.path.insert(0,os.path.dirname(__file__))
def stub(name,**attrs):
 m=types.ModuleType(name)
 for k,v in attrs.items(): setattr(m,k,v)
 sys.modules[name]=m; return m
import minds
class T(unittest.TestCase):
    def test_bad(self):
        mind={'traits':{'risk':0.25}}
        out=minds.apply_style(mind,{'learning':'all','risk':float('nan')})
        self.assertEqual(out,{'traits':{'risk':0.25}})
        self.assertEqual(minds.apply_style({'traits':'x'},{'risk':'high'}),{'traits':'x'})
        self.assertEqual(minds.apply_style(mind,'style'),mind)
    def test_good(self):
        out=minds.apply_style({'traits':{}},{'learning':{'dopamine':True},'risk':0.5})
        self.assertEqual(out,{'traits':{'risk':0.5},'learning':{'dopamine':True}})
if __name__=='__main__': unittest.main()
