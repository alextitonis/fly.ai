import os,sys,unittest,math,struct
sys.path.insert(0,os.path.join(os.path.dirname(__file__),'..'))
from flyai_compute.data import f32_bytes, f64_bytes
class T(unittest.TestCase):
    def test_bad(self):
        for fn in (f32_bytes,f64_bytes):
            for xs in ([True],[float('nan')],[float('inf')],['1'],[None]):
                with self.assertRaises(ValueError): fn(xs)
    def test_good(self):
        self.assertEqual(len(f64_bytes([1,2.5])),16); self.assertEqual(len(f32_bytes([1])),4)
if __name__=='__main__': unittest.main()
