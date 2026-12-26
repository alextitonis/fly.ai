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

import random
stub("feedflow"); stub("launches")
stub("minds",FEE_LOG_BY={},tube=lambda mind,s:1.0)
stub("episode",AMOUNT=1.0,DT=0.01); stub("settings",clean=lambda s:s)
stub("prices",TOKENS=[("USDG","USDG","0x0","stable")],BY_SYMBOL={"USDG":("USDG","USDG","0x0","stable")})
import market as m
class Rng:
    def random(self): return 0.99
    def standard_normal(self): return 0.0
    def uniform(self,a,b): return a
out,ev=m.move_prices([{"symbol":"BTC","price":25.0,"regime":"calm"},{"symbol":"FLY1","price":1.0}],Rng())
assert out[0]["price"]>0 and out[1]["price"]==1.0
assert m.fee_of("USDG")==m.STABLE_FEE and m.fee_of("BTC")==m.FEE
assert m.new_portfolio("fly1")["eth"]==m.CASH_START
pf={"holdings":{"BTC":{"qty":1.0}}}
assert m.field_of_view(pf,{},["BTC","SOL","ETH"],1,random.Random(1),False,always={"ETH"})>={"BTC","ETH"}
bad(lambda:m.move_prices("BTC",Rng()),lambda:m.move_prices([{"symbol":"BTC","price":float("nan")}],Rng()),
 lambda:m.move_prices([{"symbol":"BTC","price":"25"}],Rng()),lambda:m.move_prices([{"symbol":"BTC","price":25,"regime":"wild"}],Rng()),
 lambda:m.move_prices([{"price":25}],Rng()),lambda:m.move_prices([],None),
 lambda:m.fee_of(True),lambda:m.fee_of(""),lambda:m.fee_of(None),
 lambda:m.new_portfolio(True),lambda:m.new_portfolio(""),lambda:m.new_portfolio(7),
 lambda:m.field_of_view(pf,{},["BTC","SOL"],True,random.Random(1),False),
 lambda:m.field_of_view(pf,{},["BTC","SOL"],1.5,random.Random(1),False),
 lambda:m.field_of_view(pf,{},"BTC",1,random.Random(1),False),
 lambda:m.field_of_view(pf,{},["BTC","BTC"],1,random.Random(1),False),
 lambda:m.field_of_view({"holdings":{"BTC":{"qty":float("nan")}}},{},["BTC"],1,random.Random(1),False),
 lambda:m.field_of_view(pf,{},["BTC"],1,random.Random(1),"yes"),
 lambda:m.field_of_view(pf,{},["BTC"],1,random.Random(1),False,always="BTC"))
m._eth_usd[0]=float("nan"); bad(lambda:m.new_portfolio("fly1")); m._eth_usd[0]=m.CASH_START
print("ok")
