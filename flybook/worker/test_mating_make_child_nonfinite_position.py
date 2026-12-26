import os,sys,unittest,math,types
sys.path.insert(0,os.path.dirname(__file__))
def stub(name,**attrs):
 m=types.ModuleType(name)
 for k,v in attrs.items(): setattr(m,k,v)
 sys.modules[name]=m; return m
stub('settings',breed=lambda a,b,rng:{}); stub('patch',REACH=0.2)
import mating,random
class T(unittest.TestCase):
    def parent(self,**kw):
        d={'id':'a','owner':'o1','name':'Alpha','color':'#112233','patch_id':'p','x':0.5,'y':0.5,'generation':2}
        d.update(kw); return d
    def test_bad(self):
        a=self.parent(x=float('nan'),y=float('inf'),generation='3')
        b=self.parent(id='b',owner='o2',name='Beta')
        child=mating.make_child(a,b,set(),random.Random(1))
        self.assertTrue(0.4<child['x']<0.6 and 0.4<child['y']<0.6,child)
        self.assertEqual(child['generation'],3)
    def test_good(self):
        child=mating.make_child(self.parent(),self.parent(id='b',owner='o2',name='Beta'),set(),random.Random(2))
        self.assertEqual(child['generation'],3); self.assertTrue(child['auto_born'])
if __name__=='__main__': unittest.main()
