import os,sys,unittest,math,types
sys.path.insert(0,os.path.dirname(__file__))
def stub(name,**attrs):
 m=types.ModuleType(name)
 for k,v in attrs.items(): setattr(m,k,v)
 sys.modules[name]=m; return m
stub('launches')
import feedflow
class T(unittest.TestCase):
    def test_bad(self):
        for post in (None,'post',[],{'actions':'jumped'},{'actions':[None,'x',{'key':7},{}]}):
            self.assertEqual(feedflow.acts(post),set(),post)
    def test_good(self):
        self.assertEqual(feedflow.acts({'actions':[{'key':'jumped'},{'key':'turned'}]}),{'jumped','turned'})
        self.assertEqual(feedflow.acts({}),set())
if __name__=='__main__': unittest.main()
