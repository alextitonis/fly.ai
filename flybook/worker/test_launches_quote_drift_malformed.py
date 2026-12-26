import sys,types
def stub(name,**kw):
    m=types.ModuleType(name)
    for k,v in kw.items(): setattr(m,k,v)
    sys.modules[name]=m; return m
def bad(*fns):
    for fn in fns:
        try: fn()
        except ValueError: continue
        raise AssertionError("no ValueError")

stub("requests")
import launches as m
coin={"kind":"fly","status":"live","symbol":"AAA","pool_eth":1.0,"pool_tokens":1000.0,"price":0.001}
assert 0 < m.quote_sell(dict(coin),10) < 0.01
class Rng:
    def __init__(self,v): self.v=v
    def standard_normal(self): return self.v
coins=[dict(coin)]; assert m.drift(coins,Rng(0.0))==[] and coins[0]["pool_eth"]==1.0
bad(lambda:m.quote_sell(coin,True),lambda:m.quote_sell(coin,-1),lambda:m.quote_sell(coin,"10"),
 lambda:m.quote_sell(coin,float("nan")),lambda:m.quote_sell({**coin,"pool_eth":float("nan")},10),
 lambda:m.quote_sell({**coin,"pool_tokens":0},10),lambda:m.quote_sell("AAA",10),lambda:m.quote_sell(None,10),
 lambda:m.drift("AAA",Rng(0)),lambda:m.drift([coin],None),lambda:m.drift([coin],object()),
 lambda:m.drift([{**coin,"symbol":""}],Rng(0)),lambda:m.drift([dict(coin)],Rng(float("nan"))))
pair=[dict(coin),{**coin,"symbol":"BBB","pool_eth":float("inf")}]
bad(lambda:m.drift(pair,Rng(5.0)))
assert pair[0]["pool_eth"]==1.0, pair
print("ok")
