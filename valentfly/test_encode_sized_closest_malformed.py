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
def bad_exit(*fns):
    for fn in fns:
        try: fn()
        except (ValueError,SystemExit): continue
        raise AssertionError("no ValueError/SystemExit")

import numpy as np
from types import SimpleNamespace
import encode as m
brain=SimpleNamespace(cell_type=np.array(["ORN_A"]*12+["ORN_B"]*20+[""]*15+["ORN_C"]*5))
assert m._sized_types(brain,lambda t:t.startswith("ORN_"))==[("ORN_A",12),("ORN_B",20)]
sized=[("A",10),("B",20),("C",30)]
assert m._closest_to_median(sized,2)==["A","B"] or m._closest_to_median(sized,2)==["B","C"]
bad(lambda:m._sized_types(brain,None),
 lambda:m._sized_types(brain,lambda t:"yes"),
 lambda:m._sized_types(SimpleNamespace(cell_type=np.array([1,2,3])),lambda t:True),
 lambda:m._sized_types(SimpleNamespace(cell_type=np.array([["ORN_A"]]*12)),lambda t:True),
 lambda:m._sized_types(SimpleNamespace(),lambda t:True),
 lambda:m._closest_to_median([],1),lambda:m._closest_to_median(sized,0),
 lambda:m._closest_to_median(sized,True),lambda:m._closest_to_median(sized,1.5),
 lambda:m._closest_to_median(sized,4),
 lambda:m._closest_to_median([("A",10),("A",20)],1),
 lambda:m._closest_to_median([("A",True),("B",20)],1),
 lambda:m._closest_to_median([("A",-5),("B",20)],1),
 lambda:m._closest_to_median([("A","10"),("B",20)],1),
 lambda:m._closest_to_median([("",10),("B",20)],1),
 lambda:m._closest_to_median("AB",1))
print("ok")
