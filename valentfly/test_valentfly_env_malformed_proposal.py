import env
assert env.score_proposal([1,9,3],1)==(0.0,True)
r,ok=env.score_proposal([1,9,3],0); assert not ok and r<0
for compat,proposed in [([1,9],-1),([1,9],2),([1,9],True),([1,9],1.0),([],0),([1,float("nan")],0),([1,99],0),([1,-2],0)]:
    try:
        env.score_proposal(compat,proposed); raise AssertionError((compat,proposed))
    except ValueError: pass
print("ok")
