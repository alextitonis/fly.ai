import os,sys,unittest,math,types
sys.path.insert(0,os.path.dirname(__file__))
def stub(name,**attrs):
 m=types.ModuleType(name)
 for k,v in attrs.items(): setattr(m,k,v)
 sys.modules[name]=m; return m
stub('requests')
import launches,random
class T(unittest.TestCase):
    def test_bad(self):
        fly={'temperament':'hot','dials':[],'senses':{'eyes':'wide'}}
        self.assertEqual(launches.persona(fly,{'traits':'risky'}),'normie')
        self.assertEqual(launches.persona({},{'traits':{'risk':float('nan')}}),'normie')
    def test_good(self):
        self.assertEqual(launches.persona({},{'traits':{'risk':0.5}}),'degen')
        self.assertEqual(launches.persona({'senses':{'eyes':1.5}},{'traits':{'risk':0.1}}),'watcher')
if __name__=='__main__': unittest.main()
