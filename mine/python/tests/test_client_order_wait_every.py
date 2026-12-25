import os,sys,unittest,math,struct
sys.path.insert(0,os.path.join(os.path.dirname(__file__),'..'))
from flyai_compute.client import Fleet, Order
class T(unittest.TestCase):
    def test_bad(self):
        o=Order(Fleet(server='http://localhost'),{'id':'1','status':'done'})
        for kw in ({'every':0},{'every':-1},{'every':float('inf')},{'until':()}):
            with self.assertRaises(ValueError): o.wait(**kw)
    def test_good(self):
        o=Order(Fleet(server='http://localhost'),{'id':'1'})
        o.fleet.get=lambda p:{'status':'done'}
        self.assertEqual(o.wait(every=0.01)['status'],'done')
if __name__=='__main__': unittest.main()
