import os,sys,unittest,math,struct
sys.path.insert(0,os.path.join(os.path.dirname(__file__),'..'))
from flyai_compute.client import Fleet, Run
class T(unittest.TestCase):
    def _run(self,blob):
        r=Run(Fleet(server='http://localhost'),'r1')
        r.view=lambda points=500:{'kind':'evolve','theta':{'url':'u'}}
        r.fleet.blob=lambda u:blob
        return r
    def test_bad(self):
        with self.assertRaisesRegex(ValueError,'theta blob'): self._run(b'\x00'*12).theta()
    def test_good(self):
        self.assertEqual(len(self._run(struct.pack('<2d',1.0,2.0)).theta()),2)
if __name__=='__main__': unittest.main()
