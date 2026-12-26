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
        posts=[None,'x',{'word':'mate'},{'fly_id':'a','word':'mate'},{'fly_id':'a'},{'fly_id':'b'}]
        out=feedflow.by_fly(posts)
        self.assertEqual({k:len(v) for k,v in out.items()},{'a':2,'b':1})
    def test_good(self):
        self.assertEqual(list(feedflow.by_fly([{'fly_id':'a'}])),['a'])
if __name__=='__main__': unittest.main()
