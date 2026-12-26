import types, numpy as np, brainview
brain=types.SimpleNamespace(n=4,positions=np.array([[0.,0,0],[1,0,0],[0,0,1],[1,0,1]]))
v=brainview.BrainView(brain,{"dn":(np.array([0,1]),(255,0,0),True)},width=200,height=300)
v.observe(np.array([0])); assert v.render().shape==(300,200,3)
for fn in (lambda:brainview.BrainView(brain,{},width=10),lambda:brainview.BrainView(brain,{},height=50),
           lambda:brainview.BrainView(brain,{"x":(np.array([-1]),(1,2,3),False)}),
           lambda:brainview.BrainView(brain,{"x":(np.array([9]),(1,2,3),False)}),
           lambda:brainview.BrainView(brain,{"x":(np.array([0]),(1,2),False)}),
           lambda:brainview.BrainView(types.SimpleNamespace(n=2,positions=np.zeros((2,2))),{}),
           lambda:v.observe(np.array([-1])),lambda:v.observe(np.array([4]))):
    try: fn(); raise AssertionError(fn)
    except ValueError: pass
print("ok")
