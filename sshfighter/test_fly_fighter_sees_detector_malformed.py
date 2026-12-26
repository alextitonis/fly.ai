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

stub("flybrain",FlyBrain=object)
stub("flybrain.eyes",Eyes=object,FeatureDetectors=object,
     blob_for=lambda dx,size,alpha:(dx,size,alpha))
stub("reservoir",EXPLORE_P={"punch":0.07,"kick":0.035},MOVE_EXPLORE=0.5,MOVE_HOLD=10,
     Featurizer=object,Readout=object,Recorder=object)
import fly_fighter as m
st={"phase":"fight","you":{"x":0},"opp":{"x":30,"hitboxActive":True},
    "projectiles":[{"ownedBy":"opponent","x":10,"style":"blue"}]}
assert m.what_the_fly_sees(st)==[(30,30,1.0),(10,12,0.95)]
opp,shots,threat=m.detector_inputs(st)
assert opp==(30,30.0) and shots==[("pNone",10,22.0)] and threat==1.0
assert m.what_the_fly_sees({"phase":"idle"})==[]
def S(**kw):
    d=dict(st); d.update(kw); return d
bad(lambda:m.what_the_fly_sees([]),lambda:m.what_the_fly_sees(S(you="x")),
 lambda:m.what_the_fly_sees(S(you={"x":float("nan")})),
 lambda:m.what_the_fly_sees(S(opp={"x":"30"})),
 lambda:m.what_the_fly_sees(S(opp={"x":True})),
 lambda:m.what_the_fly_sees(S(projectiles="boom")),
 lambda:m.what_the_fly_sees(S(projectiles=[{"ownedBy":"opponent","x":float("inf")}])),
 lambda:m.what_the_fly_sees(S(projectiles=["x"])),
 lambda:m.detector_inputs(None),lambda:m.detector_inputs(S(you={"x":None})),
 lambda:m.detector_inputs(S(projectiles=[{"ownedBy":"opponent"}])))
print("ok")
