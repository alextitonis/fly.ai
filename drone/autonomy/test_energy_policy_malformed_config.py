import energy
p=energy.EnergyPolicy(420,5.0); assert 0.1 < p.needed(100,10) < 1
for kw in ({"flight_time":0},{"flight_time":float("nan")},{"cruise":-1},{"reserve":1.5},{"margin":0},{"resume_at":2}):
    a={"flight_time":420,"cruise":5.0}; a.update(kw)
    try:
        energy.EnergyPolicy(**a); raise AssertionError(kw)
    except ValueError: pass
for args in [(-1,), (float("nan"),), (10,-1), (10,0,float("inf"))]:
    try:
        p.needed(*args); raise AssertionError(args)
    except ValueError: pass
print("ok")
