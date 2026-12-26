import specs
assert specs.mlp([4,8,2])["mlp"]["layers"]==[4,8,2]
assert specs.wasm_model(b"x",3)["params"]==3
for call in [lambda: specs.mlp([]),lambda: specs.mlp([4]),lambda: specs.mlp([4,0,2]),
             lambda: specs.mlp([4,True,2]),lambda: specs.mlp([4,2.5,2]),
             lambda: specs.mlp([4,2],activation="gelu"),lambda: specs.mlp([4,2],loss="huber"),
             lambda: specs.wasm_model(b"x",0),lambda: specs.wasm_model(b"x",-1),lambda: specs.wasm_model(b"x",True)]:
    try:
        call(); raise AssertionError(call)
    except ValueError: pass
print("ok")
