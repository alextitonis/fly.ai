import os,sys,unittest,math,types
sys.path.insert(0,os.path.dirname(__file__))
def stub(name,**attrs):
 m=types.ModuleType(name)
 for k,v in attrs.items(): setattr(m,k,v)
 sys.modules[name]=m; return m
stub('feedflow'); stub('launches'); stub('minds',FEE_LOG_BY={})
stub('episode',AMOUNT=0.8,DT=0.02); stub('settings',clean=lambda s:s)
stub('prices',TOKENS=[],BY_SYMBOL={})
import market
class T(unittest.TestCase):
    def test_bad(self):
        for spec in ('',' , ',None,123):
            with self.assertRaises(ValueError): market.learning_of(spec)
    def test_good(self):
        self.assertEqual(market.learning_of('all'),{'dopamine':True,'memory':True,'tubes':True})
        self.assertEqual(market.learning_of('none'),{'dopamine':False,'memory':False,'tubes':False})
        self.assertEqual(market.learning_of('dopamine, tubes'),{'dopamine':True,'memory':False,'tubes':True})
if __name__=='__main__': unittest.main()
