import os,sys,unittest,math,struct
sys.path.insert(0,os.path.join(os.path.dirname(__file__),'..'))
from flyai_compute.client import Fleet
class T(unittest.TestCase):
    def test_bad(self):
        f=Fleet(server='http://localhost'); f._req=lambda *a,**k:b'x'
        for v in (123,'',None,'../orders','a/b','a?x=1','/api/orders/1'):
            with self.assertRaises(ValueError): f.blob(v)
    def test_good(self):
        f=Fleet(server='http://localhost'); seen=[]
        f._req=lambda m,p: seen.append(p) or b'x'
        f.blob('abc123'); f.blob('/api/blobs/abc123')
        self.assertEqual(seen,['/api/blobs/abc123']*2)
if __name__=='__main__': unittest.main()
