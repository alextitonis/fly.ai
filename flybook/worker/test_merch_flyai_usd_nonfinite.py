import os,sys,unittest,math,types
sys.path.insert(0,os.path.dirname(__file__))
def stub(name,**attrs):
 m=types.ModuleType(name)
 for k,v in attrs.items(): setattr(m,k,v)
 sys.modules[name]=m; return m
stub('requests')
pil=stub('PIL'); stub('PIL.Image'); stub('PIL.ImageDraw'); stub('PIL.ImageFont')
pil.Image=sys.modules['PIL.Image']; pil.ImageDraw=sys.modules['PIL.ImageDraw']; pil.ImageFont=sys.modules['PIL.ImageFont']
stub('chain',DECIMALS=18,TOKEN='0x'+'a'*40); stub('memes')
import merch
class R:
    def __init__(self,data): self.data=data
    def json(self): return self.data
class T(unittest.TestCase):
    def test_bad(self):
        token=merch.chain.TOKEN.lower(); merch._price=None
        answers=[R({'data':{'attributes':{'token_prices':{token:'Infinity'}}}}),
                 R([])]
        merch.requests.get=lambda *a,**k: answers.pop(0)
        self.assertIsNone(merch.flyai_usd())
if __name__=='__main__': unittest.main()
