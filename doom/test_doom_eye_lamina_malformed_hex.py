import tempfile, pathlib, numpy as np, eye
eye.LAMINA=pathlib.Path(tempfile.mkdtemp())/"lamina2.npz"
hexes=np.array([[i,i%3] for i in range(8)],float); xyz=np.c_[hexes,np.zeros(8)]
np.savez(eye.LAMINA,L_hex=hexes,L_xyz=xyz,R_hex=hexes,R_xyz=xyz+10)
out=eye.lamina_xyz(["L","R"],[1,1],[1,1]); assert out.shape==(2,3) and out[1,0]>9
for args in [(["X"],[1],[1]),(["L","R"],[1],[1,1]),(["L"],[float("nan")],[1]),(["L"],[1],[float("inf")])]:
    try: eye.lamina_xyz(*args); raise AssertionError(args)
    except ValueError: pass
print("ok")
