import events
bus=events.Events(cooldown=5.0); seen=[]; bus.on("x",seen.append)
assert bus.emit("x",t=0.0,key=1) and not bus.emit("x",t=1.0,key=1) and len(seen)==1
for cd in (-1.0,float("nan"),float("inf"),True):
    try:
        events.Events(cooldown=cd); raise AssertionError(cd)
    except ValueError: pass
for name,hook in (("",seen.append),(None,seen.append),("x",None),("x",42)):
    try:
        bus.on(name,hook); raise AssertionError((name,hook))
    except ValueError: pass
print("ok")
