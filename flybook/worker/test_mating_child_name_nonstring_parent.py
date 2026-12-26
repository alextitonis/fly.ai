import os,sys,unittest,math,types
sys.path.insert(0,os.path.dirname(__file__))
def stub(name,**attrs):
 m=types.ModuleType(name)
 for k,v in attrs.items(): setattr(m,k,v)
 sys.modules[name]=m; return m
stub('settings',breed=lambda a,b,rng:{}); stub('patch',REACH=0.2)
import mating,random
class T(unittest.TestCase):
    def test_bad(self):
        for a,b in ((None,None),(123,'Beta'),('Alpha',None)):
            name=mating.child_name(a,b,set(),random.Random(1))
            self.assertTrue(name and name[0].isalnum(),name)
        self.assertTrue(mating.child_name('Alpha','Beta','taken-string',random.Random(1)))
    def test_good(self):
        name=mating.child_name('Alpha','Beta',set(),random.Random(1))
        self.assertTrue(mating.NAME.match(name),name)
if __name__=='__main__': unittest.main()
