import os,sys,unittest,math,types
sys.path.insert(0,os.path.dirname(__file__))
def stub(name,**attrs):
 m=types.ModuleType(name)
 for k,v in attrs.items(): setattr(m,k,v)
 sys.modules[name]=m; return m
stub('requests')
import launches,random
class T(unittest.TestCase):
    def test_bad(self):
        for name in (None,123,['Lambo']):
            self.assertEqual(launches.symbol_for(name,set()),'FLY')
        self.assertTrue(launches.symbol_for('Lambo Larva','LAMBO'))
    def test_good(self):
        self.assertEqual(launches.symbol_for('Lambo Larva',set()),'LAMBO')
        self.assertNotEqual(launches.symbol_for('Lambo Larva',{'LAMBO'}),'LAMBO')
if __name__=='__main__': unittest.main()
