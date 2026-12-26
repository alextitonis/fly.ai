import os,sys,unittest,math,types
sys.path.insert(0,os.path.dirname(__file__))
def stub(name,**attrs):
 m=types.ModuleType(name)
 for k,v in attrs.items(): setattr(m,k,v)
 sys.modules[name]=m; return m
stub('actions',ACTIONS=[],ActionReader=object)
stub('calibrate',MODEL=None,git_sha=lambda:'')
stub('episode',Episodes=object,features=lambda c:c)
fb=stub('flybrain'); fb.reservoir=stub('flybrain.reservoir',Readout=object)
stub('patch',WORD_OF={},PatchRunner=object); stub('settings',PRESETS={}); stub('tick',load_model=lambda:None)
import readout
class T(unittest.TestCase):
    def good(self):
        return {'cva_ratio':1.0,'precision':{'a':(0.9,10)},'postable':['a','b','c','d'],
                'hallucination_rate':0.1,'direct_right':0.7,'buzz_rest':0.2,'buzz_threat':0.9}
    def test_bad(self):
        for m in (None,{},{'cva_ratio':float('nan')},dict(self.good(),precision={'a':(float('nan'),3)}),
                  dict(self.good(),postable=None)):
            self.assertFalse(any(readout.verdict(m).values()),m)
    def test_good(self):
        self.assertTrue(all(readout.verdict(self.good()).values()))
        self.assertFalse(readout.verdict(dict(self.good(),cva_ratio=3.0))['C1 cVA not over-posted'])
if __name__=='__main__': unittest.main()
