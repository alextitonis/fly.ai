import numpy as np, audio
rng=np.random.default_rng(0); v=audio.Voice()
pcm=v.synthesize(np.ones(5,np.float32),0.02,22050,0.0,rng); assert len(pcm)>0
assert np.all(audio.mix_turns(1,[np.zeros(2),np.ones(2)])==1)
for env,dt,sr,noise in [(np.array([1.0,float("nan")],np.float32),0.02,22050,0.0),
                        (np.array([-1.0],np.float32),0.02,22050,0.0),
                        (np.ones(5,np.float32),0,22050,0.0),(np.ones(5,np.float32),float("nan"),22050,0.0),
                        (np.ones(5,np.float32),0.02,0,0.0),(np.ones(5,np.float32),0.02,22050,-0.1),
                        (np.ones(5,np.float32),0.02,22050,float("inf"))]:
    try:
        audio.Voice().synthesize(env,dt,sr,noise,rng); raise AssertionError((env,dt,sr,noise))
    except ValueError: pass
for i in (-1,2,True):
    try:
        audio.mix_turns(i,[np.zeros(2),np.ones(2)]); raise AssertionError(i)
    except ValueError: pass
print("ok")
