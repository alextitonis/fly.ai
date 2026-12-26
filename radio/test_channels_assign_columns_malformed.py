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

stub("flytalk",CONTEXTS={"baseline":[],"mate":[],"threat":[],"food":[]})
import channels as m
cast=m.assign_columns()
assert [c.column for c in cast]==list(range(len(cast)))
orig=m.SHOWS
def show(sid,members):
    return m.Show(sid,sid,"tag",members)
mem=lambda name:m.Member("fly",name,"baseline")
m.SHOWS=[show("a",[mem("A")]),show("b",[mem("B"),mem("C")])]
assert [c.column for c in m.assign_columns()]==[0,1,2]
dup=[show("a",[mem("A")]),show("a",[mem("B")])]
m.SHOWS=dup
bad(lambda:m.assign_columns())
assert all(c.column is None for s in dup for c in s.cast)
m.SHOWS=[show("a",[])]
bad(lambda:m.assign_columns())
s=show("a",[mem("A")]); s.cast=[object()]; m.SHOWS=[s]
bad(lambda:m.assign_columns())
shared=mem("S"); m.SHOWS=[show("a",[shared]),show("b",[shared])]
bad(lambda:m.assign_columns())
m.SHOWS=[]
bad(lambda:m.assign_columns())
m.SHOWS=orig
print("ok")
