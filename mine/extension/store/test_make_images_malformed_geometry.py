from PIL import Image
import make_images as m
assert m.backdrop(20,10).size==(20,10)
assert m.framed(Image.new("RGB",(10,20)),10)[0].size==(5,10)
for fn in (lambda:m.backdrop(True,10),lambda:m.backdrop(0,10),lambda:m.backdrop(10.5,10),
 lambda:m.backdrop(10,-5),lambda:m.framed(Image.new("RGB",(10,20)),0),
 lambda:m.framed(None,10),lambda:m.logo(0),lambda:m.logo(-3),lambda:m.font("",12),
 lambda:m.font("a/b.ttf",12),lambda:m.font("segoeui.ttf",0)):
    try: fn(); raise AssertionError(fn)
    except ValueError: pass
print("ok")
