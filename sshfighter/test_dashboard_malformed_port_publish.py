import threading,types
import numpy as np, fly_dashboard as d
dash=object.__new__(d.Dashboard)
dash.pos_index=np.array([0,1]);dash.cond=threading.Condition();dash.seq=0
dash.mid=None;dash.opp_name="";dash.rng=np.random.default_rng(0)
fly=types.SimpleNamespace(frame_spikes=np.array([0]),brain=types.SimpleNamespace(groups={}),
 decoder=types.SimpleNamespace(snapshot=lambda:{}),features=types.SimpleNamespace(last={}),step_ms=1.0)
dash.set_match("m1","opp");dash.publish({"you":{},"opp":{}},{},fly);assert dash.seq==1
for fn in (lambda:d.Dashboard(None,port=0),lambda:d.Dashboard(None,port=70000),
 lambda:d.Dashboard(None,port="8777"),lambda:dash.set_match(123),
 lambda:dash.publish([],{},fly),lambda:dash.publish({"projectiles":["x"]},{},fly)):
    try: fn(); raise AssertionError(fn)
    except ValueError: pass
print("ok")
