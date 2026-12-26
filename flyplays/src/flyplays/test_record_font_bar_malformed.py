import record
assert record.font(16) is not None
calls=[]
class D:
    def rounded_rectangle(self,*a,**k): calls.append(a)
    def text(self,*a,**k): pass
r=object.__new__(record.Recorder); r.f_small=None; r._bar(D(),0,0,100,0.5,(1,2,3),"x"); assert calls
for fn in (lambda:record.font(0),lambda:record.font(-3),lambda:record.font(True),lambda:record.font(12.5),
           lambda:record.font(16,bold="yes"),lambda:r._bar(D(),0,0,100,float("nan"),(1,2,3),"x"),
           lambda:r._bar(D(),0,0,-5,0.5,(1,2,3),"x"),lambda:r._bar(D(),0,0,100,float("inf"),(1,2,3),"x")):
    try: fn(); raise AssertionError(fn)
    except ValueError: pass
print("ok")
