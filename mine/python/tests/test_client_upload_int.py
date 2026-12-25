import os,sys,unittest,math,struct
sys.path.insert(0,os.path.join(os.path.dirname(__file__),'..'))
from flyai_compute.client import Fleet
class T(unittest.TestCase):
    def test_bad(self):
        f=Fleet(server='http://localhost'); f._req=lambda *a,**k:{'hash':'h'}
        for v in (5,'abc',None,[1,2]):
            with self.assertRaises(ValueError): f.upload(v)
    def test_good(self):
        f=Fleet(server='http://localhost'); seen=[]
        f._req=lambda m,p,raw=None: seen.append(raw) or {'hash':'h'}
        self.assertEqual(f.upload(bytearray(b'ab')),'h'); self.assertEqual(seen,[b'ab'])
if __name__=='__main__': unittest.main()
