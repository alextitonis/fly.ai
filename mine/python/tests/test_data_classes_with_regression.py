import os,sys,unittest,math,struct
sys.path.insert(0,os.path.join(os.path.dirname(__file__),'..'))
from flyai_compute.data import encode_shard
class T(unittest.TestCase):
    def test_bad(self):
        with self.assertRaises(ValueError): encode_shard([[1.0],[2.0]],[0.5,1.5],classes=3)
    def test_good(self):
        self.assertTrue(encode_shard([[1.0],[2.0]],[0,1],classes=2))
        self.assertTrue(encode_shard([[1.0]],[0.5]))
if __name__=='__main__': unittest.main()
