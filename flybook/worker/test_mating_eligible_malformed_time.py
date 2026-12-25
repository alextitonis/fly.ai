import os,sys,unittest,math
sys.path.insert(0,os.path.dirname(__file__))
import types,sys,datetime as dt
for name,attrs in (('settings',{'breed':lambda a,b,rng:{}}),('patch',{'REACH':0.1})):
    m=types.ModuleType(name)
    for k,v in attrs.items(): setattr(m,k,v)
    sys.modules.setdefault(name,m)
import mating
NOW=dt.datetime(2026,12,26,tzinfo=dt.timezone.utc)
class T(unittest.TestCase):
    def test_bad(self):
        flies=[{'id':'1','owner':'a','last_mated_at':'not-a-date'},
               {'id':'2','owner':'b','last_mated_at':'2026-12-25T12:00:00'},
               {'id':'3','owner':'c','last_mated_at':'2026-12-20T00:00:00Z'}]
        self.assertEqual([f['id'] for f in mating.eligible(flies,NOW)],['3'])
if __name__=='__main__': unittest.main()
