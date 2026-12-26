import numpy as np, export_circuit as e
def circuit(**kw):
 c={"n":2,"start":[0,1,1],"post":[1],"w":[0.5],"bias":[0.0,0.0],"decay":0.5,"gain":1.0,
    "tonic":0.0,"noise_p":0.0,"noise_amp":0.0}
 c.update(kw);return c
assert e.simulate(circuit(),None,1).tolist()==[0.0,0.0]
assert e.simulate(circuit(),np.array([0]),1)[0]>0
nan=float("nan")
for fn in (lambda:e.simulate(circuit(decay=nan),None,1),lambda:e.simulate(circuit(noise_p=2),None,1),
 lambda:e.simulate(circuit(bias=[0.0]),None,1),lambda:e.simulate(circuit(start=[0,1,0]),None,1),
 lambda:e.simulate(circuit(post=[9]),None,1),lambda:e.simulate(circuit(w=[nan]),None,1),
 lambda:e.simulate(circuit(),None,1,steps=10),lambda:e.simulate(circuit(),np.array([9]),1),
 lambda:e.simulate(circuit(),None,-1)):
    try: fn(); raise AssertionError(fn)
    except ValueError: pass
print("ok")
