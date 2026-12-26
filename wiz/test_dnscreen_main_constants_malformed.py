import sys,types
def stub(name,**kw):
    m=types.ModuleType(name)
    for k,v in kw.items(): setattr(m,k,v)
    sys.modules[name]=m; return m
def bad(*fns):
    for fn in fns:
        try: fn()
        except ValueError: continue
        raise AssertionError("no ValueError")
def load_pkg(modname,filename,pkg="pkg"):
    import importlib.util
    parts=pkg.split(".")
    for i in range(len(parts)):
        q=".".join(parts[:i+1])
        if q not in sys.modules:
            p=types.ModuleType(q); p.__path__=[]; sys.modules[q]=p
    import os; spec=importlib.util.spec_from_file_location(f"{pkg}.{modname}",os.path.join(os.path.dirname(os.path.abspath(__file__)),filename))
    m=importlib.util.module_from_spec(spec); sys.modules[f"{pkg}.{modname}"]=m; spec.loader.exec_module(m); return m

import copy, tempfile
import numpy as np
from pathlib import Path
calls=[]
class Brain:
    cell_type=np.array(["DNg100","MDN"]); side=np.array(["L","R"])
    superclass=np.array(["descending_neuron","descending_neuron"]); dt=0.01
    def __init__(self,**kw): calls.append(kw)
    def reset(self,seed): pass
stub("flybrain",FlyBrain=Brain)
stub("probe",STEPS=10,cells=lambda brain,types,s:np.array([0]),
     run=lambda brain,stim,steps,watch:np.zeros((len(watch),8)))
import dnscreen as m
out=Path(tempfile.mkdtemp())/"dnscreen.json"; m.Path=lambda p:out
m.main(); assert out.exists() and len(calls)==1
orig=(m.VOLTS,copy.deepcopy(m.STIMULI),copy.deepcopy(m.WALK))
def setbad(v=None,s=None,w=None):
    m.VOLTS,m.STIMULI,m.WALK=orig[0],copy.deepcopy(orig[1]),copy.deepcopy(orig[2])
    if v is not None: m.VOLTS=v
    if s is not None: m.STIMULI=s
    if w is not None: m.WALK=w
    bad(lambda:m.main())
for v in (float("nan"),0,-0.5,2.0,"0.5",True): setbad(v=v)
for s in ({},{"x":[]},{"x":[(["LC4"],"X")]},{"x":[([],"L")]},{"x":[("","L")]},{"x":[(["LC4"],)]},{"":[ (["LC4"],"L")]}):
    setbad(s=s)
for w in ({},{"forward":[],"backward":["MDN"]},{"forward":["DNg100"]},{"forward":[1],"backward":["MDN"]}):
    setbad(w=w)
m.VOLTS,m.STIMULI,m.WALK=orig
assert len(calls)==1
print("ok")
