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

stub("pkg.data")
m=load_pkg("client","client.py")
assert str(m.ApiError(404,"no"))=="404: no"
f=m.Fleet.__new__(m.Fleet); seen=[]
f._req=lambda method,path,body=None,raw=None,auth=None:(seen.append((method,path,auth)),{"id":"abc"})[1]
assert f.get("/api/config")=={"id":"abc"}; assert f.post("/api/x",{"a":1})=={"id":"abc"}; assert f.order("abc").id=="abc"; assert f.run("r1").id=="r1"
bad(lambda:m.ApiError(True,"x"),lambda:m.ApiError(99,"x"),lambda:m.ApiError(600,"x"),lambda:m.ApiError(404.0,"x"),
 lambda:m.ApiError(404,None),lambda:f.get(""),lambda:f.get("api/x"),lambda:f.get("/a b"),lambda:f.get(None),
 lambda:f.get("/a\n"),lambda:f.post("x",{}),lambda:f.post("/x",{},auth=""),lambda:f.post("/x",{},auth=123),
 lambda:f.order(""),lambda:f.order("../x"),lambda:f.order("a/b"),lambda:f.order(None),lambda:f.run("a?b"),lambda:f.run("a#b"))
print("ok")
