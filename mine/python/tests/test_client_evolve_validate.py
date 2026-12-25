import os,sys,unittest,math,struct
sys.path.insert(0,os.path.join(os.path.dirname(__file__),'..'))
from flyai_compute.client import Fleet
from flyai_compute.specs import sphere
class T(unittest.TestCase):
    def test_bad(self):
        f=Fleet(server='http://localhost'); f.upload=lambda b:self.fail('uploaded before validating')
        for kw in ({'dim':0},{'dim':True},{'dim':2.5},{'dim':3,'generations':0},{'dim':3,'pairs':0},{'dim':3,'sigma':-1},{'dim':3,'lr':float('nan')},{'dim':3,'theta0':[0.0,1.0]}):
            with self.assertRaises(ValueError): f.evolve(sphere([1,2,3]),**kw)
    def test_good(self):
        f=Fleet(server='http://localhost'); f._start=lambda spec,w,o:spec
        self.assertEqual(f.evolve(sphere([1,2]),dim=2)['dim'],2)
if __name__=='__main__': unittest.main()
