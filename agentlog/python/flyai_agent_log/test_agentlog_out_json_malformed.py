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

import io, contextlib, json
stub("agentlogpkg",SERVER="https://example.test",ApiError=type("ApiError",(Exception,),{}),
     Client=object,agent_file_entry=None,check_log=None,fetch_log=None,generate_key=None,
     sign_day=None,tamper=None,trade_line=None,verify_day=None)
m=load_pkg("cli","__main__.py",pkg="agentlogpkg")
buf=io.StringIO()
with contextlib.redirect_stdout(buf): m._out({"a":[1,0.5,True,None]}); m._out("valid")
assert json.loads(buf.getvalue().split("valid")[0])=={"a":[1,0.5,True,None]}
bad(lambda:m._out(float("nan")),lambda:m._out({"x":float("inf")}),lambda:m._out({1:"x"}),
    lambda:m._out({"x":{2:3}}),lambda:m._out({1,2}),lambda:m._out(object()),
    lambda:m._out(b"bytes"),lambda:m._out([float("-inf")]))
print("ok")
