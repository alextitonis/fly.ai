import os,sys,unittest,math,struct
sys.path.insert(0,os.path.join(os.path.dirname(__file__),'..'))
from flyai_compute.data import encode_shard
class T(unittest.TestCase):
    def test_bad(self):
        for x,y in (([[float('nan')]],[[1.0]]),([[float('inf')]],[[1.0]]),([[True]],[[1.0]]),([[1.0]],[[float('nan')]]),([[10**400]],[[1.0]]),([['1']],[[1.0]])):
            with self.assertRaises(ValueError): encode_shard(x,y)
    def test_good(self):
        self.assertTrue(encode_shard([[1,2]],[[0.5]]))
if __name__=='__main__': unittest.main()
