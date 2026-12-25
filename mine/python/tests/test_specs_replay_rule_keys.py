import os,sys,unittest,math,struct
sys.path.insert(0,os.path.join(os.path.dirname(__file__),'..'))
from flyai_compute.specs import replay
class T(unittest.TestCase):
    def test_bad(self):
        for d,r,k in ((b'',{'a':1},[{'k':1}]),(b'x',{},[{'k':1}]),(b'x',{'a':float('nan')},[{'k':1}]),(b'x',{'a':1},[]),(b'x',{'a':1},['k']),(None,{'a':1},[{'k':1}])):
            with self.assertRaises(ValueError): replay(d,r,k)
    def test_good(self):
        self.assertEqual(replay(b'x',{'a':1},[{'k':1}])['builtin'],'replay')
if __name__=='__main__': unittest.main()
