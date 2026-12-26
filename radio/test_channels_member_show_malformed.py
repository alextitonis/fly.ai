import sys, types
ft=types.ModuleType("flytalk"); ft.CONTEXTS={"baseline":1,"mate":2,"threat":3,"food":4}; sys.modules["flytalk"]=ft
import channels as ch
m=ch.Member("fly","N","baseline",pitch=0.9,tone=0.5); assert m.pitch==0.9
for kw in ({"pitch":float("nan")},{"pitch":0},{"tone":-1},{"tone":float("inf")}):
    try:
        ch.Member("fly","N","baseline",**kw); raise AssertionError(kw)
    except ValueError: pass
cast=[m,ch.Member("fly","M","mate")]
assert ch.Show("s","S","t",cast,turn_seconds=(2.5,4.0),noise=0.03).noise==0.03
for kw in ({"noise":float("nan")},{"noise":-1},{"turn_seconds":(0,4)},{"turn_seconds":(2.5,)},{"turn_seconds":(2.5,float("inf"))}):
    try:
        ch.Show("s","S","t",cast,**kw); raise AssertionError(kw)
    except ValueError: pass
print("ok")
