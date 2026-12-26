import sys, types, os, importlib.util
D=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,D)
def load(pkg,name):
    p=types.ModuleType(pkg); p.__path__=[D]; sys.modules[pkg]=p
    spec=importlib.util.spec_from_file_location(f"{pkg}.{name}",os.path.join(D,name+".py"))
    m=importlib.util.module_from_spec(spec); sys.modules[f"{pkg}.{name}"]=m; spec.loader.exec_module(m); return m
import json
client=load("flyai_compute","client")
class Fleet:
    site="x"
    def __init__(self,rows,blobs): self.rows,self.blobs=rows,blobs
    def get(self,path): return {"rows":self.rows,"more":False}
    def blob(self,url): return self.blobs[url]
rows=[{"index":0,"output":"junk"},{"index":1,"output":{"url":"u1"}},
      {"index":2,"output":{"url":"u2"}},{"index":3,"output":{"url":"u3"}}]
blobs={"u1":json.dumps({"texts":["hi"]}),"u2":json.dumps({"nope":1}),"u3":"not json"}
o=client.Order(Fleet(rows,blobs),{"id":"o1"}); o.prompts=4; o.batch=1
assert o.texts()==[None,"hi",None,None],o.texts()
print("ok")
