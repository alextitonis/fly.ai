import os,sys,unittest,math,struct
sys.path.insert(0,os.path.join(os.path.dirname(__file__),'..'))
from flyai_compute.client import Fleet
class T(unittest.TestCase):
    def test_bad(self):
        f=Fleet(server='http://localhost')
        f.quote=lambda *a: self.fail('quoted before validating')
        for kw in ({'hours':0},{'hours':-1},{'hours':float('nan')},{'max_parallel':0},{'max_parallel':-2},{'max_parallel':1.5},{'max_parallel':True}):
            with self.assertRaises(ValueError): f.create({'kind':'x'},wallet='0x1',**kw)
if __name__=='__main__': unittest.main()
