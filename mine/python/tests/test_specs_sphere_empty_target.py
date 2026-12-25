import os,sys,unittest,math,struct
sys.path.insert(0,os.path.join(os.path.dirname(__file__),'..'))
from flyai_compute.specs import sphere, rastrigin
class T(unittest.TestCase):
    def test_bad(self):
        for fn in (sphere,rastrigin):
            with self.assertRaises(ValueError): fn([])
    def test_good(self):
        self.assertEqual(sphere([1,2])['target'],[1,2]); self.assertNotIn('target',sphere())
if __name__=='__main__': unittest.main()
