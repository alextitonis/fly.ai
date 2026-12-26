import game as g
class Clock:
 def install(self,time=0): pass
 def pause_at(self,t): pass
 def run_for(self,ms): pass
class Page:
 clock=Clock()
 def add_init_script(self,s): pass
 def goto(self,url,wait_until=None): pass
 def evaluate(self,*a): return {"state":1}
 class keyboard:
  @staticmethod
  def press(k): pass
class Ctx:
 def route(self,*a): pass
 def new_page(self): return Page()
 def unroute_all(self,**k): pass
 def close(self): pass
class Browser:
 def new_context(self,viewport=None): return Ctx()
game=g.Game(Browser(),1)
assert game.step(16)=={"state":1} and game.step(0)=={"state":1}
nan=float("nan")
for fn in (lambda:g.Game(Browser(),1.5),lambda:g.Game(Browser(),-1),lambda:g.Game(Browser(),True),
 lambda:g.Game(Browser(),1,gap=-5),lambda:g.Game(Browser(),1,gap=1.5),lambda:g.Game(Browser(),1,easy="yes"),
 lambda:game.step(-5),lambda:game.step(nan),lambda:game.step("16")):
    try: fn(); raise AssertionError(fn)
    except ValueError: pass
print("ok")
