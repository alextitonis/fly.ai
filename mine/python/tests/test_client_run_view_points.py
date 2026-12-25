import os,sys,unittest,math,struct
sys.path.insert(0,os.path.join(os.path.dirname(__file__),'..'))
from flyai_compute.client import Fleet, Run
class T(unittest.TestCase):
    def test_bad(self):
        r=Run(Fleet(server='http://localhost'),'r1'); r.fleet.get=lambda p:{}
        for v in (-1,1.5,True,'10'):
            with self.assertRaises(ValueError): r.view(v)
    def test_good(self):
        r=Run(Fleet(server='http://localhost'),'r1'); seen=[]
        r.fleet.get=lambda p: seen.append(p) or {}
        r.view(0); self.assertEqual(seen,['/api/runs/r1?points=0'])
if __name__=='__main__': unittest.main()
