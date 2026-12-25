import os,sys,unittest,math,struct
sys.path.insert(0,os.path.join(os.path.dirname(__file__),'..'))
from flyai_compute.client import Fleet
class T(unittest.TestCase):
    def test_bad(self):
        for kw in ({'server':None},{'server':''},{'server':'fly.dev'},{'site':123},{'timeout':0},{'timeout':-1},{'timeout':float('nan')},{'timeout':True},{'timeout':'60'}):
            with self.assertRaises(ValueError): Fleet(**kw)
    def test_good(self):
        self.assertEqual(Fleet(server='http://localhost:8790/').server,'http://localhost:8790')
if __name__=='__main__': unittest.main()
