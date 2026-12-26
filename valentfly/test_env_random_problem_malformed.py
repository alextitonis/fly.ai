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

import random
m=load("env","env.py")
assert len(m.random_problem(random.Random(0)))==5
assert all(0<=c<=10 for c in m.random_problem(random.Random(1)))
class R:
    def __init__(self,v): self.v=v
    def randint(self,a,b): return self.v
bad(lambda:m.random_problem(None),lambda:m.random_problem(0),lambda:m.random_problem("x"),
 lambda:m.random_problem(R(True)),lambda:m.random_problem(R(1.5)),lambda:m.random_problem(R("5")),
 lambda:m.random_problem(R(-1)),lambda:m.random_problem(R(11)),lambda:m.random_problem(R(None)))
print("ok")
