import os, tempfile, nbpaths
assert nbpaths.show(nbpaths.NOTEBOOKS/"x.csv")==f"{nbpaths.NOTEBOOKS.name}/x.csv"
os.chdir(tempfile.gettempdir())
for fn in (lambda:nbpaths.out_dir(None),lambda:nbpaths.out_dir(123),lambda:nbpaths.out_dir(b"x"),
           lambda:nbpaths.show(None),lambda:nbpaths.show(""),lambda:nbpaths.show(b"x"),lambda:nbpaths.show(123)):
    try: fn(); raise AssertionError(fn)
    except ValueError: pass
print("ok")
