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
    if pkg not in sys.modules:
        p=types.ModuleType(pkg); p.__path__=[]; sys.modules[pkg]=p
    import os; spec=importlib.util.spec_from_file_location(f"{pkg}.{modname}",os.path.join(os.path.dirname(os.path.abspath(__file__)),filename))
    m=importlib.util.module_from_spec(spec); sys.modules[f"{pkg}.{modname}"]=m; spec.loader.exec_module(m); return m
stub("pkg.core",Link=object)
m=load_pkg("udp_link","udp_link.py")
link=m.UdpLink(group="127.0.0.1",port=0); assert link.port>0; link._sock.close()
bad(lambda:m.UdpLink(group="127.0.0.1",port=True),lambda:m.UdpLink(group="127.0.0.1",port=70000),
 lambda:m.UdpLink(group="127.0.0.1",port=0,max_age=float("nan")),lambda:m.UdpLink(group="127.0.0.1",port=0,max_age=-1),
 lambda:m.UdpLink(group="127.0.0.1",port=0,ttl=-1),lambda:m.UdpLink(group="127.0.0.1",port=0,version=0),
 lambda:m.UdpLink(group="127.0.0.1",port=0,down=(5,5)),lambda:m.UdpLink(group="127.0.0.1",port=0,down=(1,)),
 lambda:m.UdpLink(group="127.0.0.1",port=0,seed=True))
print("ok")
