import numpy as np, encode
class Brain:
    cell_type=np.array([f"ORN_{i}" for i in range(6) for _ in range(20)])
    superclass=None
    def cells(self,types): return [types[0]]
b=Brain(); assert len(encode.pick_seat_types(b,3))==3
for n in (0,-1,True,2.5):
    try:
        encode.pick_seat_types(b,n); raise AssertionError(n)
    except ValueError: pass
e=encode.Encoder(b,3); assert e.stimulate(0,1.5)[1]==1.5
for seat,s in [(-1,1.0),(3,1.0),(0,float("nan"))]:
    try:
        e.stimulate(seat,s); raise AssertionError((seat,s))
    except ValueError: pass
print("ok")
