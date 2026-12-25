import os,sys,unittest,math,struct
sys.path.insert(0,os.path.join(os.path.dirname(__file__),'..'))
from flyai_compute.data import split
class T(unittest.TestCase):
    def test_bad(self):
        for n in (-5,2.5,True,'10',None):
            with self.assertRaises(ValueError): split(n,2)
    def test_good(self):
        self.assertEqual(split(10,3),[(0,3),(3,6),(6,10)]); self.assertEqual(split(0,3),[(0,0)])
if __name__=='__main__': unittest.main()
