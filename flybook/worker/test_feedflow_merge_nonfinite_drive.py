import os,sys,unittest,math,types
sys.path.insert(0,os.path.dirname(__file__))
def stub(name,**attrs):
 m=types.ModuleType(name)
 for k,v in attrs.items(): setattr(m,k,v)
 sys.modules[name]=m; return m
def _live(c): return c.get('kind')=='fly' and c.get('status','live')=='live'
def _buy(c,flow): c['price']=c['price']*(1+flow); return flow
stub('launches',live=_live,buy=_buy)
import feedflow
class T(unittest.TestCase):
    def test_bad(self):
        out=feedflow.merge({'target':{'A':float('inf')}},
            {'target':{'A':1,'B':float('nan')},'threat':{'C':'x'},'why':{'A':'no'}})
        self.assertEqual(out,{'target':{'A':1.0},'threat':{},'why':{}})
    def test_good(self):
        out=feedflow.merge({'target':{'A':0.5},'threat':{},'why':{'A':[1]}},
                           {'target':{'A':0.25},'threat':{'B':1},'why':{'A':[2]}})
        self.assertEqual(out,{'target':{'A':0.75},'threat':{'B':1.0},'why':{'A':[1,2]}})
if __name__=='__main__': unittest.main()
