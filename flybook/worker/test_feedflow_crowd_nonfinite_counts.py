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
    def coin(self,sym,creator): return {'symbol':sym,'creator':creator,'kind':'fly','status':'live','price':1.0}
    def test_bad(self):
        coins=[self.coin('A','a'),self.coin('B','b'),self.coin('C','c')]
        events=feedflow.crowd(coins,{'a':float('nan'),'b':float('inf'),'c':10},{'b':'3'})
        self.assertEqual([e['symbol'] for e in events],['C'])
        self.assertEqual([c['price'] for c in coins[:2]],[1.0,1.0])
    def test_good(self):
        coins=[self.coin('C','c')]
        events=feedflow.crowd(coins,{'c':10},{})
        self.assertEqual(events[0]['likes'],10); self.assertGreater(coins[0]['price'],1.0)
if __name__=='__main__': unittest.main()
