import os,sys,unittest,math,struct
sys.path.insert(0,os.path.join(os.path.dirname(__file__),'..'))
from flyai_compute.client import Fleet
from flyai_compute.specs import mlp
class T(unittest.TestCase):
    def test_bad(self):
        f=Fleet(server='http://localhost'); f.upload=lambda b:self.fail('uploaded before validating')
        x=[[1.0],[2.0]]; y=[0,1]
        for kw in ({'rounds':0},{'batch':-1},{'shards':0},{'lr':float('nan')},{'outer_momentum':2},{'eval':(x,)},{'shards_per_round':0}):
            with self.assertRaises(ValueError): f.train(mlp([1,2]),x,y,**kw)
    def test_good(self):
        f=Fleet(server='http://localhost'); f.upload=lambda b:'h'; f._start=lambda spec,w,o:spec
        self.assertEqual(f.train(mlp([1,2]),[[1.0],[2.0]],[0,1],shards=1)['rounds'],50)
if __name__=='__main__': unittest.main()
