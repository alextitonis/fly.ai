import sys,types
m=types.ModuleType("launches");m.live=lambda c:True;m.buy=lambda c,f:c.update(price=c["price"]*(1+f));sys.modules["launches"]=m
import feedflow as f
assert f.mood([{"word":"threat","actions":[{"key":"jumped"}]}])=={"threat":0.25}
assert f.crowd([{"creator":"a","symbol":"A","price":1.0}],{"a":10},{})[0]["likes"]==10
nan=float("nan")
for fn in (lambda:f.acts({"actions":"jumped"}),lambda:f.acts({"actions":[{"key":1}]}),
 lambda:f.mood("x"),lambda:f.by_fly([{"fly_id":1}]),
 lambda:f.crowd([{"creator":"a","symbol":"A","price":1.0}],{"a":nan},{}),
 lambda:f.crowd([{"creator":"a","symbol":"A","price":1.0}],{"a":-1},{}),
 lambda:f.crowd([{"creator":"a","symbol":"A","price":1.0}],{"a":1.5},{}),
 lambda:f.merge({"target":{"A":nan},"threat":{},"why":{}},{"target":{},"threat":{},"why":{}})):
    try: fn(); raise AssertionError(fn)
    except ValueError: pass
print("ok")
