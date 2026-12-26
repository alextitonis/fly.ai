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
stub("flybrain",FlyBrain=object); stub("flybrain.reservoir",Trace=object,run=lambda *a,**k:None)
stub("env",NUM_CANDIDATES=2,COMPAT_MAX=10); stub("encode",Encoder=object)
import season as m
good={"rounds":[{"kind":"date","candidate":0,"revealed_value":5,"value_before":0.5},
 {"kind":"propose","candidate":1,"value_before":0.9}],"correct":True,"proposed":1,"true_best":1,
 "compat":[5,9],"dates_used":1,"total_reward":9.0}
assert any("Episode 1" in l for l in m.narrate_season(good,1,["ORN_A","ORN_B"]))
with tempfile.TemporaryDirectory() as d:
    tp=os.path.join(d,"t.html"); open(tp,"w").write("__SEASONS_JSON__")
    op=os.path.join(d,"o.html"); m.render_site([good],op,tp); assert "proposed" in open(op).read()
    bad(lambda:m.render_site([{"x":float("nan")}],op,tp),lambda:m.render_site("nope",op,tp),
     lambda:m.render_site([],"",tp),lambda:m.render_site([],op,""),lambda:m.render_site([{1:object()}],op,tp))
bad(lambda:m.narrate_season(good,True,["ORN_A","ORN_B"]),lambda:m.narrate_season(good,"1",["ORN_A","ORN_B"]),
 lambda:m.narrate_season(good,1,"ORN_A"),lambda:m.narrate_season(good,1,[]),
 lambda:m.narrate_season({**good,"correct":"yes"},1,["ORN_A","ORN_B"]),
 lambda:m.narrate_season({**good,"total_reward":float("nan")},1,["ORN_A","ORN_B"]),
 lambda:m.narrate_season({**good,"proposed":5},1,["ORN_A","ORN_B"]),
 lambda:m.narrate_season({**good,"rounds":[{"kind":"date","candidate":9,"revealed_value":1,"value_before":0.1}]},1,["ORN_A","ORN_B"]))
print("ok")
