import os,sys,unittest,math,struct
sys.path.insert(0,os.path.join(os.path.dirname(__file__),'..'))
from flyai_compute.data import decode_shard, encode_shard, MAGIC
class T(unittest.TestCase):
    def test_bad(self):
        for hdr in ((1,1,7,1),(0,1,0,1),(1,0,0,1),(1,1,0,0),(1,1,1,0)):
            b=MAGIC+struct.pack('<4I',*hdr)+struct.pack('<2f',1.0,2.0)
            with self.assertRaises(ValueError): decode_shard(b)
    def test_good(self):
        self.assertEqual(decode_shard(encode_shard([[1.0]],[0.5]))['y'],[[0.5]])
if __name__=='__main__': unittest.main()
