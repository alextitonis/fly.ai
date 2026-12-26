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
OURS={'o1':{'design_id':7,'margin':5.0,'owner':'u1'}}
def order(variant): return {'id':'ord1','createdAt':'2026-12-01T00:00:00Z','offers':[None,{'id':'o1','variant':variant}]}
class T(unittest.TestCase):
    def test_bad(self):
        for v in ({'quantity':-2,'unitPrice':{'value':20}},{'quantity':2.9,'unitPrice':{'value':20}},
                  {'quantity':True,'unitPrice':{'value':20}},{'quantity':1,'unitPrice':{'value':'inf'}},
                  {'quantity':1,'unitPrice':{'value':20},'unitCost':{'value':'nan'}}):
            self.assertEqual(merch.sale_rows(order(v),OURS),[],v)
    def test_good(self):
        rows=merch.sale_rows(order({'id':'v1','quantity':2,'unitPrice':{'value':20},'unitCost':{'value':12}}),OURS)
        self.assertEqual((rows[0]['quantity'],rows[0]['profit']), (2,16.0))
if __name__=='__main__': unittest.main()
