import os,sys,unittest,math,types
sys.path.insert(0,os.path.dirname(__file__))
def stub(name,**attrs):
 m=types.ModuleType(name)
 for k,v in attrs.items(): setattr(m,k,v)
 sys.modules[name]=m; return m
import settings
class T(unittest.TestCase):
    def test_bad(self):
        spec=settings.public_spec()
        spec['senses'][0]['key']='mutated'
        spec['presets'][1]['settings']['senses']['eyes']=9.9
        try:
            self.assertEqual(settings.SENSES[0]['key'],'eyes')
            self.assertNotEqual(settings.PRESETS[1]['settings']['senses']['eyes'],9.9)
        finally:
            settings.SENSES[0]['key']='eyes'
            settings.PRESETS[1]['settings']['senses']['eyes']=2.0
    def test_good(self):
        spec=settings.public_spec()
        self.assertEqual(spec['senses'][0]['key'],'eyes')
        self.assertIn('standard',[p['key'] for p in spec['presets']])
if __name__=='__main__': unittest.main()
