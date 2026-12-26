import sys,types
e=types.ModuleType("eye");sys.modules["eye"]=e
m=types.ModuleType("fly");m.DEFAULT={"fire":15.0};m.Fly=object;sys.modules["fly"]=m
g=types.ModuleType("game");g.Doom=object;sys.modules["game"]=g
import play as p
assert p.seeds("2-4")==[2,3,4] and p.settings(["fire=9"])["fire"]==9.0
for fn in (lambda:p.seeds("5-1"),lambda:p.seeds(""),lambda:p.seeds(5),lambda:p.seeds("-3"),
 lambda:p.settings("fire=9"),lambda:p.settings(["fire=nan"]),lambda:p.settings(["fire"]),
 lambda:p.settings(["bogus=1"]),lambda:p.settings(["fire=inf"])):
    try: fn(); raise AssertionError(fn)
    except ValueError: pass
print("ok")
