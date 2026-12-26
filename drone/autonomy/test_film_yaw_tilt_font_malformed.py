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
import os, types
pkg=stub("pkg"); pkg.__path__=[os.path.dirname(os.path.abspath(__file__))]
mj=stub("mujoco"); mj.mjtGeom=types.SimpleNamespace(mjGEOM_BOX=1,mjGEOM_CYLINDER=2,mjGEOM_CAPSULE=3,mjGEOM_SPHERE=4,mjGEOM_ELLIPSOID=5)
stub("pkg.run_sim"); stub("pkg.sim_backend",HERE=".",_footprint=object); stub("forest",FILM_ONLY=7)
import pkg.film as m
assert m._yaw(0)==[1.0,0.0,0.0,0.0] and m._tilt(1,0)==[1.0,0.0,0.0,0.0] and m._font("x.ttf",12) is not None
bad(lambda:m._yaw(float("nan")),lambda:m._yaw(True),lambda:m._tilt(3,0.5),lambda:m._tilt(-1,0.5),
 lambda:m._tilt(0,float("inf")),lambda:m._font("",12),lambda:m._font("x.ttf",0),lambda:m._font("x.ttf",True))
print("ok")
