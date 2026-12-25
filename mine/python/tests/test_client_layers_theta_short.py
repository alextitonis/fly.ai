import os,sys,unittest,math,struct
sys.path.insert(0,os.path.join(os.path.dirname(__file__),'..'))
from flyai_compute.client import Fleet, Run
class T(unittest.TestCase):
    def _run(self,theta):
        r=Run(Fleet(server='http://localhost'),'r1')
        r.view=lambda points=500:{'spec':{'model':{'mlp':{'layers':[2,3]}}}}
        r.theta=lambda best=False:(__import__('numpy').array(theta) if __import__('importlib.util',fromlist=['util']).find_spec('numpy') else theta)
        return r
    def test_bad(self):
        with self.assertRaisesRegex(ValueError,'theta has'): self._run([0.0]*5).layers()
    def test_good(self):
        self.assertEqual(len(self._run([0.0]*9).layers()),1)
if __name__=='__main__': unittest.main()
