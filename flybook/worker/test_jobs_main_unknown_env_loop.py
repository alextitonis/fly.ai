import os,sys,unittest,math,types
sys.path.insert(0,os.path.dirname(__file__))
def stub(name,**attrs):
 m=types.ModuleType(name)
 for k,v in attrs.items(): setattr(m,k,v)
 sys.modules[name]=m; return m
import jobs
class T(unittest.TestCase):
    def run_main(self,raw):
        started=[]
        old_start,old_env=jobs.start,os.environ.get('FLYBOOK_JOBS')
        jobs.start=lambda names: started.extend(names) or []
        stub('tick',main=lambda: None)
        os.environ['FLYBOOK_JOBS']=raw
        try: jobs.main()
        finally:
            jobs.start=old_start
            if old_env is None: os.environ.pop('FLYBOOK_JOBS',None)
            else: os.environ['FLYBOOK_JOBS']=old_env
        return started
    def test_bad(self):
        with self.assertRaises(ValueError): self.run_main('keeper,typo')
        with self.assertRaises(ValueError): self.run_main('keeper,keeper')
    def test_good(self):
        self.assertEqual(self.run_main('keeper, merch'),['keeper','merch'])
        self.assertEqual(self.run_main(''),[])
if __name__=='__main__': unittest.main()
