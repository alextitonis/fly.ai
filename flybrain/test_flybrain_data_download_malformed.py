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

import os, tempfile
import data as m
with tempfile.TemporaryDirectory() as d:
    for name in m.FILES: open(os.path.join(d,name),"wb").write(b"x")
    assert m.has_data(d); assert str(m.ensure_data(d))==d
    assert str(m.download(d,url="https://example.com/brain"))==d
    bad(lambda:m.has_data(""),lambda:m.has_data(123),lambda:m.has_data(None),
     lambda:m.ensure_data(""),lambda:m.ensure_data(123),
     lambda:m.download("",url="https://example.com"),lambda:m.download(d,url=""),
     lambda:m.download(d,url="ftp://example.com"),lambda:m.download(d,url="https://"),
     lambda:m.download(d,url=123),lambda:m.download(d,force="yes"),lambda:m.download(d,force=1))
print("ok")
