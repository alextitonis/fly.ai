import os,sys,unittest,math,types
sys.path.insert(0,os.path.dirname(__file__))
def stub(name,**attrs):
 m=types.ModuleType(name)
 for k,v in attrs.items(): setattr(m,k,v)
 sys.modules[name]=m; return m
stub('requests')
import autopilot
class T(unittest.TestCase):
    def test_bad(self):
        p=autopilot.plan(autopilot.Flags(True,True,True),autopilot.Today(pokes=-9,likes=-3,duels=-1,breeds='x'))
        self.assertEqual(p.likes,autopilot.LIKES_DAY)
        p2=autopilot.plan(autopilot.Flags(True),autopilot.Today(pokes=autopilot.POKES_MAX,likes=float('nan')))
        self.assertFalse(p2.poke); self.assertEqual(p2.likes,autopilot.LIKES_DAY)
    def test_good(self):
        p=autopilot.plan(autopilot.Flags(True,True,True),autopilot.Today(pokes=1,likes=2,duels=3,breeds=0))
        self.assertTrue(p.poke); self.assertEqual(p.likes,3); self.assertFalse(p.duel); self.assertTrue(p.breed)
if __name__=='__main__': unittest.main()
