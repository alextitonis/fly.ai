import os,sys,unittest,math,types
sys.path.insert(0,os.path.dirname(__file__))
def stub(name,**attrs):
 m=types.ModuleType(name)
 for k,v in attrs.items(): setattr(m,k,v)
 sys.modules[name]=m; return m
stub('launches',STRANGER=0.1,TRUST={'friends':0.5})
stub('market',RANGE_V2={'target':(0.25,0.8),'threat':(0.006,0.025),'wind':(0.05,0.4)})
stub('actions',ActionReader=object); stub('episode',Episodes=object); stub('settings',clean=lambda s:s)
import social_dose_check as dose
class T(unittest.TestCase):
    def test_bad(self):
        for sense,strength in (('target',1.5),('target',-0.1),('target',float('nan')),
                               ('target',True),('bogus',0.5),(None,0.5)):
            with self.assertRaises(ValueError): dose.amount(sense,strength)
    def test_good(self):
        self.assertEqual(dose.amount('target',0),0.25)
        self.assertEqual(dose.amount('target',1),0.8)
        self.assertAlmostEqual(dose.amount('wind',0.5),0.225)
if __name__=='__main__': unittest.main()
