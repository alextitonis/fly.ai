import fly_brain as f
assert f.sense_of("someone brought pizza")=="taste" and f.sense_of("")=="nothing"
for fn in (lambda:f.sense_of(None),lambda:f.sense_of(123),lambda:f.react(None,"bogus"),
 lambda:f.react((1,2,3,4),"threat",seed=-1),lambda:f.react((1,2,3,4),"threat",message=1),
 lambda:f.react("x","threat")):
    try: fn(); raise AssertionError(fn)
    except ValueError: pass
print("ok")
