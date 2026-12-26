import sys,types
m=types.ModuleType("fly");m.DEFAULT={"threshold":6.0,"spread":0.35};m.Fly=object;m.View=object;sys.modules["fly"]=m
g=types.ModuleType("game");g.Game=object;sys.modules["game"]=g
import play as p
assert p.seeds("1-3,5")==[1,2,3,5] and p.settings(["threshold=7"])["threshold"]==7.0
for fn in (lambda:p.seeds("5-1"),lambda:p.seeds(""),lambda:p.seeds(None),lambda:p.seeds("1,,2"),
 lambda:p.seeds("1.5"),lambda:p.settings("threshold=7"),lambda:p.settings(["threshold=nan"]),
 lambda:p.settings(["threshold=inf"]),lambda:p.settings(["bogus=1"]),lambda:p.settings([123])):
    try: fn(); raise AssertionError(fn)
    except ValueError: pass
print("ok")
