import stats
lo,hi=stats.wilson(5,10); assert 0<lo<0.5<hi<1,(lo,hi)
assert stats.wilson(0,0)[0]!=stats.wilson(0,0)[0]
for args in [(float("nan"),10),(5,float("inf")),(5,10,float("nan")),(5,10,float("inf"))]:
    try:
        stats.wilson(*args); raise AssertionError(args)
    except ValueError: pass
print("ok")
