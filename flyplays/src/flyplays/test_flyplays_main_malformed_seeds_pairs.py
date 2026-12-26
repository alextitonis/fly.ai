import importlib.util,pathlib
spec=importlib.util.spec_from_file_location("fp_main",pathlib.Path(__file__).with_name("__main__.py"))
p=importlib.util.module_from_spec(spec);spec.loader.exec_module(p)
assert p.seeds("1-3")==[1,2,3] and p.pairs(["a=1,b=2"])=={"a":1.0,"b":2.0}
assert p.pairs(["level=e1m1"],cast=None)=={"level":"e1m1"} and p.value("3")==3 and p.value("true") is True
for fn in (lambda:p.seeds("5-1"),lambda:p.seeds(5),lambda:p.pairs(["=1"]),lambda:p.pairs(["a=nan"]),
 lambda:p.pairs("a=1"),lambda:p.pairs(["a"]),lambda:p.value("nan"),lambda:p.value("inf"),
 lambda:p.value(""),lambda:p.value(None)):
    try: fn(); raise AssertionError(fn)
    except ValueError: pass
print("ok")
