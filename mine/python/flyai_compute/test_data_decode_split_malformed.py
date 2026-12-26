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

import struct
import data as m
shard=m.encode_shard([[1.0,2.0],[3.0,4.0]],[0,1])
d=m.decode_shard(shard); assert d["rows"]==2 and d["y"]==[0,1] and d["x"][1]==[3.0,4.0]
assert m.split(10,3)==[(0,3),(3,6),(6,10)]
def hdr(rows,xd,kind,yd,body=b""):
    return m.MAGIC+struct.pack("<4I",rows,xd,kind,yd)+body
bad(lambda:m.decode_shard(shard[:-1]),lambda:m.decode_shard(shard+b"x"),
 lambda:m.decode_shard(hdr(1,1,2,1,struct.pack("<2f",1.0,2.0))),
 lambda:m.decode_shard(hdr(1,1,0,0,struct.pack("<fI",1.0,0))),
 lambda:m.decode_shard(hdr(0,1,0,1)),lambda:m.decode_shard(hdr(1,0,0,1,struct.pack("<I",0))),
 lambda:m.decode_shard(hdr(1,1,0,2,struct.pack("<fI",float("nan"),0))),
 lambda:m.decode_shard(hdr(1,1,0,2,struct.pack("<fI",1.0,2))),
 lambda:m.decode_shard(hdr(1,1,1,1,struct.pack("<2f",1.0,float("inf")))),
 lambda:m.decode_shard("not bytes"),lambda:m.decode_shard(None),lambda:m.decode_shard(b"FLYDATA1"),
 lambda:m.split(10,0),lambda:m.split(10,-1),lambda:m.split(0,1),lambda:m.split(-5,2),
 lambda:m.split(10,True),lambda:m.split(10,2.5),lambda:m.split("10",2),lambda:m.split(10,None))
print("ok")
