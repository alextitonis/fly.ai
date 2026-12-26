import sys, types, datetime as dt
s=types.ModuleType("settings"); s.breed=lambda a,b,r:{}; sys.modules["settings"]=s
p=types.ModuleType("patch"); p.REACH=0.1; sys.modules["patch"]=p
import numpy as np, mating
now=dt.datetime(2026,12,26,tzinfo=dt.timezone.utc)
good={"id":"a","owner":"o1","created_at":"2026-12-20T00:00:00+00:00"}
flies=[good,{"id":"b","owner":"o2","created_at":"not-a-time"},
       {"id":"c","owner":"o3","last_mated_at":"2026-12-20T00:00:00"},None,{"id":"d"}]
assert [f["id"] for f in mating.eligible(flies,now)]==["a","c"]
assert mating.matched_pairs([{"id":"a","owner":"o1"},{"id":"b","owner":"o2"}],1,np.random.default_rng(0))
for fn in (lambda:mating.eligible(flies,dt.datetime(2026,12,26)),lambda:mating.eligible(flies,"now"),
           lambda:mating.matched_pairs([],-1,np.random.default_rng(0)),
           lambda:mating.matched_pairs([],True,np.random.default_rng(0))):
    try: fn(); raise AssertionError(fn)
    except ValueError: pass
print("ok")
