import os,sys,unittest,math,struct
sys.path.insert(0,os.path.join(os.path.dirname(__file__),'..'))
from flyai_compute.specs import wasm_model
class T(unittest.TestCase):
    def test_bad(self):
        for v in (b'', '', None, 123):
            with self.assertRaises(ValueError): wasm_model(v,10)
    def test_good(self):
        self.assertEqual(wasm_model('m.wasm',10),{'wasm':'m.wasm','params':10})
if __name__=='__main__': unittest.main()
