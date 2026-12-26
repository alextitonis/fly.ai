import data
assert data.decode_shard(data.encode_shard([[1.0,2.0],[3.0,4.0]],[0,1]))["y"]==[0,1]
for x,y,kw in [([[float("inf")]], [0],{}),([[float("nan")]], [0],{}),([[True]],[0],{}),
               ([[1.0],[2.0]],[True,False],{}),([[1.0]],[[float("inf")]],{}),([[1.0]],[0],{"classes":True})]:
    try:
        data.encode_shard(x,y,**kw); raise AssertionError((x,y,kw))
    except ValueError: pass
print("ok")
