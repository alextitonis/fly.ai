import os,sys,unittest,math,struct
sys.path.insert(0,os.path.join(os.path.dirname(__file__),'..'))
from flyai_compute.specs import brain
class T(unittest.TestCase):
    def test_bad(self):
        ok=[{'types':['LC4']}]
        for i,t in (([],ok),(ok,[]),([{'types':[]}],ok),([{'types':'LC4'}],ok),([{'type':['LC4']}],ok),(ok,[{'types':['DNp01'],'weight':float('nan')}]),('LC4',ok)):
            with self.assertRaises(ValueError): brain(i,t)
    def test_good(self):
        self.assertEqual(brain([{'types':['LC4']}], [{'types':['DNp01'],'weight':1}])['builtin'],'brain')
if __name__=='__main__': unittest.main()
