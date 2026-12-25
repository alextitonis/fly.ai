import os,sys,unittest,math,struct
sys.path.insert(0,os.path.join(os.path.dirname(__file__),'..'))
from flyai_compute.client import Fleet
class T(unittest.TestCase):
    def test_bad(self):
        f=Fleet(server='http://localhost'); f.upload=lambda b:self.fail('uploaded before validating')
        for p,kw in ((['a'],{'batch':0}),(['a'],{'batch':-1}),('hello',{}),([],{}),(['a'],{'max_tokens':0}),(['a'],{'share':1.5}),(['a'],{'prefix':0})):
            with self.assertRaises(ValueError): f.complete(p,**kw)
    def test_good(self):
        f=Fleet(server='http://localhost'); f.upload=lambda b:'h'
        f.create=lambda spec,wallet,**o: type('O',(),{'spec':spec})()
        self.assertEqual(f.complete(['a','b'],batch=1).spec['inputs'],['h','h'])
if __name__=='__main__': unittest.main()
