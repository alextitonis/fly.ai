import os,sys,unittest,math,types
sys.path.insert(0,os.path.dirname(__file__))
def stub(name,**attrs):
 m=types.ModuleType(name)
 for k,v in attrs.items(): setattr(m,k,v)
 sys.modules[name]=m; return m
import minds,random
class T(unittest.TestCase):
    def test_bad(self):
        self.assertEqual(minds.situation({},float('nan')),[0.0,0.0,0.0,0.0])
        self.assertEqual(minds.situation({'target':'x','wind':{'chop':0.5}},0.25),[0.0,0.0,0.5,0.25])
    def test_good(self):
        drive={'target':{'move':1.5},'threat':{'move':-2.0},'wind':{'chop':0.75}}
        self.assertEqual(minds.situation(drive,0.5),[1.5,-2.0,0.75,0.5])
if __name__=='__main__': unittest.main()
