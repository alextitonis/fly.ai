import os,sys,unittest,math,struct
sys.path.insert(0,os.path.join(os.path.dirname(__file__),'..'))
from flyai_compute.data import decode_shard, encode_shard
class T(unittest.TestCase):
    def test_bad(self):
        good=encode_shard([[1.0,2.0],[3.0,4.0]],[0,1])
        for bad in (b'',b'FLYDATA1',good[:20],good[:-1],good+b'\x00','nope',None):
            with self.assertRaises(ValueError): decode_shard(bad)
    def test_good(self):
        self.assertEqual(decode_shard(encode_shard([[1.0]],[0]))['y'],[0])
if __name__=='__main__': unittest.main()
