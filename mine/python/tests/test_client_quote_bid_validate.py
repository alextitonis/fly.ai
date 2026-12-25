import os,sys,unittest,math,struct
sys.path.insert(0,os.path.join(os.path.dirname(__file__),'..'))
from flyai_compute.client import Fleet
class T(unittest.TestCase):
    def test_bad(self):
        f=Fleet(server='http://localhost'); f.post=lambda p,b:b
        for bid in (0,-1,True,float('nan'),'abc'):
            with self.assertRaises(ValueError): f.quote({},bid)
    def test_good(self):
        f=Fleet(server='http://localhost'); f.post=lambda p,b:b
        self.assertEqual(f.quote({},'0.5'),{'spec':{},'bid':'0.5'})
        self.assertEqual(f.quote({}),{'spec':{}})
if __name__=='__main__': unittest.main()
