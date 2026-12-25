import os,sys,unittest,math
sys.path.insert(0,os.path.dirname(__file__))
import types,sys
sys.modules.setdefault('launches',types.ModuleType('launches'))
import feedflow
class T(unittest.TestCase):
    def test_bad(self):
        self.assertEqual(feedflow.acts({'actions':[None,'jumped',{'key':'jumped'}]}),{'jumped'})
        self.assertEqual(feedflow.mood([{'word':'threat','actions':[None]}]),{'threat':0.25})
    def test_good(self):
        self.assertEqual(feedflow.acts({'actions':[{'key':'turned'}]}),{'turned'})
if __name__=='__main__': unittest.main()
