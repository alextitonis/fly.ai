import specs
assert specs.brain([{"types":["LC4"]}],[{"types":["DNp01"]}])["steps"]==150
assert specs.replay(b"d",{},[])["block"]==96
for call in [lambda: specs.brain([],[{"types":["x"]}]),
             lambda: specs.brain([{"types":["x"]}],[{"types":["y"]}],steps=0),
             lambda: specs.brain([{"types":["x"]}],[{"types":["y"]}],steps=True),
             lambda: specs.brain([{"types":["x"]}],[{"types":["y"]}],gain=float("nan")),
             lambda: specs.brain([{"types":["x"]}],[{"types":["y"]}],cost=float("inf")),
             lambda: specs.replay(b"d",{},[],block=0),lambda: specs.replay(b"d",{},[],every=-1),
             lambda: specs.replay(b"d",{},[],fee=-0.1),lambda: specs.replay(b"d",{},[],fee=float("nan")),
             lambda: specs.replay(b"d",{},[],usd=0)]:
    try:
        call(); raise AssertionError(call)
    except ValueError: pass
print("ok")
