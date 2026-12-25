import os,sys,unittest,math,struct
sys.path.insert(0,os.path.join(os.path.dirname(__file__),'..'))
from flyai_compute.data import label_classes
class T(unittest.TestCase):
    def test_bad(self):
        for y in ([True,False],[-1,0],[-2],[0,1],):
            if y==[0,1]: continue
            with self.assertRaises(ValueError): label_classes(y)
    def test_good(self):
        self.assertEqual(label_classes([0,2]),3); self.assertIsNone(label_classes([0.5]))
if __name__=='__main__': unittest.main()
