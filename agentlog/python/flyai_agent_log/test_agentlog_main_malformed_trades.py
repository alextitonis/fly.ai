import sys,types,pathlib,importlib
pkg=types.ModuleType("pkg");pkg.__path__=[str(pathlib.Path(__file__).parent)]
pkg.SERVER="https://example.invalid";pkg.ApiError=Exception;pkg.Client=object
pkg.agent_file_entry=pkg.check_log=pkg.fetch_log=pkg.generate_key=pkg.sign_day=pkg.tamper=pkg.verify_day=lambda *a,**k:None
pkg.trade_line=lambda **kw:"line:"+kw["symbol"]
sys.modules["pkg"]=pkg
m=importlib.import_module("pkg.__main__")
assert m.read_trades('[{"symbol":"A"}]')==["line:A"]
assert m.read_trades('{"symbol":"B"}\n"ready"')==["line:B","ready"] and m.read_trades("")==[]
for fn in (lambda:m.read_trades('[""]'),lambda:m.read_trades("[1,2]"),lambda:m.read_trades("123"),
 lambda:m.read_trades(None),lambda:m.read_trades('[{"symbol":"A"},2]'),lambda:m.main("sign"),
 lambda:m.main([123])):
    try: fn(); raise AssertionError(fn)
    except ValueError: pass
print("ok")
