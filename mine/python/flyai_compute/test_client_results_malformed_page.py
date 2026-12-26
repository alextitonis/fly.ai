import sys, types, os, importlib.util
D=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,D)
def load(pkg,name):
    p=types.ModuleType(pkg); p.__path__=[D]; sys.modules[pkg]=p
    spec=importlib.util.spec_from_file_location(f"{pkg}.{name}",os.path.join(D,name+".py"))
    m=importlib.util.module_from_spec(spec); sys.modules[f"{pkg}.{name}"]=m; spec.loader.exec_module(m); return m
client=load("flyai_compute","client")
class Fleet:
    site="x"
    def __init__(self,pages): self.pages=pages
    def get(self,path): return self.pages.pop(0)
o=client.Order(Fleet([{"rows":[{"index":2},None,{"index":"1"},{"index":0}],"more":True,"next":0}]),{"id":"o1"})
assert [r["index"] for r in o.results()]==[0,2]
o=client.Order(Fleet(["junk"]),{"id":"o1"}); assert o.results()==[]
o=client.Order(Fleet([{"rows":[{"index":1}],"more":True,"next":5},{"rows":[{"index":0}],"more":False}]),{"id":"o1"})
assert [r["index"] for r in o.results()]==[0,1]
print("ok")
