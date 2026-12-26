import sys,types,os,importlib.util
def stub(name,**kw):
    m=types.ModuleType(name)
    for k,v in kw.items(): setattr(m,k,v)
    sys.modules[name]=m; return m
def bad(*fns):
    for fn in fns:
        try: fn()
        except ValueError: continue
        raise AssertionError("no ValueError")
def load(modname,filename):
    spec=importlib.util.spec_from_file_location(modname,os.path.join(os.path.dirname(os.path.abspath(__file__)),filename))
    m=importlib.util.module_from_spec(spec); sys.modules[modname]=m; spec.loader.exec_module(m); return m

import numpy as np
stub("mujoco",mju_euler2Quat=lambda q,e,o:None)
# world.py does `from .control import Controller`: load as package member
pkg=types.ModuleType("sim"); pkg.__path__=[]; sys.modules["sim"]=pkg
stub("sim.control",Controller=object)
spec=importlib.util.spec_from_file_location("sim.world",os.path.join(os.path.dirname(os.path.abspath(__file__)),"world.py"))
m=importlib.util.module_from_spec(spec); sys.modules["sim.world"]=m; spec.loader.exec_module(m)
assert m.Thing("fruit",0.1,1.0,0.2).kind=="fruit"
lead=m.Leader(np.random.default_rng(0),[(1.2,0.8)])
lead.step(0.01); assert np.isfinite(lead.pos).all()
bad(lambda:m.Thing("rock",0,1,0.2),lambda:m.Thing("",0,1,0.2),lambda:m.Thing(None,0,1,0.2),
 lambda:m.Thing("fruit",float("nan"),1,0.2),lambda:m.Thing("fruit",0,float("inf"),0.2),
 lambda:m.Thing("fruit",0,-1,0.2),lambda:m.Thing("fruit",0,1,-0.2),lambda:m.Thing("fruit",True,1,0.2),
 lambda:m.Thing("fruit",0,1,"big"),
 lambda:m.Leader(None,[]),lambda:m.Leader(np.random.default_rng(0),None),
 lambda:m.Leader(np.random.default_rng(0),[(1,)]),lambda:m.Leader(np.random.default_rng(0),[(float("nan"),0)]),
 lambda:m.Leader(np.random.default_rng(0),[("x",0)]),lambda:m.Leader(np.random.default_rng(0),[(True,0)]),
 lambda:lead.step(float("nan")),lambda:lead.step(float("inf")),lambda:lead.step(0),
 lambda:lead.step(-0.01),lambda:lead.step(True),lambda:lead.step("0.01"))
print("ok")
