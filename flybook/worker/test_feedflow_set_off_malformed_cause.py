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
        posts=[None,{'fly_id':'me','cause':'loom','actions':[]},
               {'fly_id':'me','cause':{'from_fly_id':'n','channel':'loom'},'actions':[]}]
        self.assertEqual(feedflow.set_off('me',posts,{'n':'COIN'}),{'target':{},'threat':{},'why':{}})
    def test_good(self):
        posts=[{'fly_id':'me','cause':{'from_fly_id':'n','channel':'loom'},'actions':[]}]
        out=feedflow.set_off('me',posts,{'n':['COIN']})
        self.assertEqual(out['threat'],{'COIN':0.5})
if __name__=='__main__': unittest.main()
