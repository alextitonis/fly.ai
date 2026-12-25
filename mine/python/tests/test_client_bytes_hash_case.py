import os,sys,unittest,math,struct
sys.path.insert(0,os.path.join(os.path.dirname(__file__),'..'))
from flyai_compute.client import Fleet
class T(unittest.TestCase):
    def test_bad(self):
        f=Fleet(server='http://localhost'); f.upload=lambda b:'h'
        for v in (123,None,b''):
            with self.assertRaises(ValueError): f._bytes(v)
    def test_good(self):
        f=Fleet(server='http://localhost')
        self.assertEqual(f._bytes('AB'*32),'ab'*32)
if __name__=='__main__': unittest.main()
