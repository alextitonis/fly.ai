import os,sys,unittest,math,types
sys.path.insert(0,os.path.dirname(__file__))
def stub(name,**attrs):
 m=types.ModuleType(name)
 for k,v in attrs.items(): setattr(m,k,v)
 sys.modules[name]=m; return m
stub('requests')
pil=stub('PIL'); pil.Image=stub('PIL.Image'); pil.ImageDraw=stub('PIL.ImageDraw'); pil.ImageFont=stub('PIL.ImageFont')
stub('chain',DECIMALS=18); stub('memes')
import merch
import datetime as dt
class T(unittest.TestCase):
    def test_bad(self):
        for sale in (None,{},{'status':'CONFIRMED','ordered_at':'not-a-date'},
                     {'status':'CONFIRMED','ordered_at':123}):
            self.assertFalse(merch.payable(sale),sale)
        old=(dt.datetime.now(dt.timezone.utc)-dt.timedelta(days=40)).replace(tzinfo=None).isoformat()
        self.assertTrue(merch.payable({'status':'CONFIRMED','ordered_at':old}))
    def test_good(self):
        self.assertTrue(merch.payable({'status':'SHIPPED'}))
        self.assertFalse(merch.payable({'status':'CANCELLED','ordered_at':'2020-01-01T00:00:00Z'}))
        recent=dt.datetime.now(dt.timezone.utc).isoformat()
        self.assertFalse(merch.payable({'status':'CONFIRMED','ordered_at':recent}))
if __name__=='__main__': unittest.main()
