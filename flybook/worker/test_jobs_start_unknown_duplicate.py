import os,sys,unittest,math
sys.path.insert(0,os.path.dirname(__file__))
import jobs
class T(unittest.TestCase):
    def test_bad(self):
        with self.assertRaises(ValueError): jobs.start(['keepr'])
        with self.assertRaises(ValueError): jobs.start(['keeper','keeper'])
    def test_good(self):
        self.assertEqual(jobs.start([]),[])
if __name__=='__main__': unittest.main()
