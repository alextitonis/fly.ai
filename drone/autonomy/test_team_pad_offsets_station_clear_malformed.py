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
import os
pkg=stub("pkg"); pkg.__path__=[os.path.dirname(os.path.abspath(__file__))]
stub("pkg.core",Command=object,Link=object,Vehicle=object); stub("pkg.energy",EnergyPolicy=object)
stub("pkg.patrol",Route=object); stub("pkg.report",Reporter=object)
import numpy as np, pkg.team as m
assert len(m.pad_offsets(3))==3 and m.station_clear(m.pad_offsets(1))>=4.0
bad(lambda:m.pad_offsets(True),lambda:m.pad_offsets(2.5),lambda:m.pad_offsets("3"),
 lambda:m.station_clear([]),lambda:m.station_clear([np.array([np.nan,0.])]),
 lambda:m.station_clear([np.array([1.,2.,3.])]),lambda:m.station_clear(None))
print("ok")
