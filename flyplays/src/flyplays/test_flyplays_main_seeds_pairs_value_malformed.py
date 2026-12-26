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

import importlib.util,os
spec=importlib.util.spec_from_file_location("flymain",os.path.join(os.path.dirname(os.path.abspath(__file__)),"__main__.py"))
m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
assert m.seeds("1-3,5")==[1,2,3,5] and m.seeds("2")==[2]
assert m.pairs(["a=1,b=2"])=={"a":1.0,"b":2.0}
assert m.pairs(["level=e1m1"],cast=None)=={"level":"e1m1"}
assert m.value("3")==3 and m.value("true") is True and m.value("e1m1")=="e1m1"
bad(lambda:m.seeds("3-1"),lambda:m.seeds(""),lambda:m.seeds("1,1"),lambda:m.seeds("1-3,2"),
 lambda:m.seeds(3),lambda:m.seeds(None),lambda:m.seeds("-5"),lambda:m.seeds("1,,2"),lambda:m.seeds("a"),
 lambda:m.pairs(["a"],cast=None),lambda:m.pairs(["=1"],cast=None),lambda:m.pairs(["a="],cast=None),
 lambda:m.pairs(["a=1","a=2"],cast=None),lambda:m.pairs("a=1",cast=None),lambda:m.pairs([1],cast=None),
 lambda:m.pairs(["a=nan"]),lambda:m.pairs(["a=inf"]),
 lambda:m.value("nan"),lambda:m.value("inf"),lambda:m.value(""),lambda:m.value(None),lambda:m.value(3))
print("ok")
