import os,sys,unittest,math,types
sys.path.insert(0,os.path.dirname(__file__))
def stub(name,**attrs):
 m=types.ModuleType(name)
 for k,v in attrs.items(): setattr(m,k,v)
 sys.modules[name]=m; return m
stub('requests')
import launches,random
class T(unittest.TestCase):
    def test_bad(self):
        for trust in (float('nan'),float('inf'),'1',True):
            with self.assertRaises(ValueError): launches.social_strength(trust)
    def test_good(self):
        self.assertEqual(launches.social_strength(0),0.0)
        self.assertTrue(0<launches.social_strength(1.0)<launches.SOCIAL_MAX)
        self.assertGreater(launches.social_strength(1.0,'threat'),launches.social_strength(1.0))
if __name__=='__main__': unittest.main()
