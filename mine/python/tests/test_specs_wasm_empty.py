import os,sys,unittest,math,struct
sys.path.insert(0,os.path.join(os.path.dirname(__file__),'..'))
from flyai_compute.specs import wasm
class T(unittest.TestCase):
    def test_bad(self):
        for v in (b'', '', None, 123, []):
            with self.assertRaises(ValueError): wasm(v)
    def test_good(self):
        self.assertEqual(wasm(b'\x00asm'),{'wasm':b'\x00asm'}); self.assertEqual(wasm('m.wasm'),{'wasm':'m.wasm'})
if __name__=='__main__': unittest.main()
