import fly
assert fly.Thing(0.1,0.2,"target").kind=="target"
d=fly.Decision(left=True,steer_hz=(10.0,2.0)); assert d.turn_hz==-8.0 and d.actions=={"left"}
f=object.__new__(fly.Fly); f.p=dict(fly.DEFAULT); f.configure(threshold=5.0); assert f.p["threshold"]==5.0
for fn in (lambda:fly.Thing(float("nan")),lambda:fly.Thing(0,-1),lambda:fly.Thing(0,0.1,"bogus"),
           lambda:fly.Thing(0,0.1,"target",key=[]),lambda:fly.Decision(left="yes"),
           lambda:fly.Decision(steer_hz=(1.0,)),lambda:fly.Decision(escape_hz=(float("nan"),0.0)),
           lambda:f.configure(spread=0),lambda:f.configure(rate_tau=float("nan")),
           lambda:f.configure(threshold=-1),lambda:f.configure(cap="big")):
    try: fn(); raise AssertionError(fn)
    except (ValueError,TypeError) as e:
        assert isinstance(e,ValueError), (fn,e)
print("ok")
