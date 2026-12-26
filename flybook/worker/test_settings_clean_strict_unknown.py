import settings
assert settings.clean({"senses":{"eyes":1.5},"dials":{"escape":"off"}},strict=True)=={
 "senses":{"eyes":1.5},"temperament":{},"dials":{"escape":"off"}}
assert settings.clean({"bogus":1})["senses"]=={}
for fn in (lambda:settings.clean({"bogus":1},strict=True),
           lambda:settings.clean({"senses":{"bogus":1.5}},strict=True),
           lambda:settings.clean({"dials":{"bogus":"off"}},strict=True),
           lambda:settings.clean([],strict=True),lambda:settings.clean({},strict="yes"),
           lambda:settings.clean({"dials":{"escape":["off"]}},strict=True)):
    try: fn(); raise AssertionError(fn)
    except ValueError: pass
print("ok")
