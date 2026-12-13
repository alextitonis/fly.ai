import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from fly_brain import sense_of


class SenseOfTest(unittest.TestCase):
    def test_keyword_inside_another_word_is_not_a_sense(self):
        self.assertEqual(sense_of("that was great"), "nothing")
        self.assertEqual(sense_of("please update the file"), "nothing")
        self.assertEqual(sense_of("a candidate arrived"), "nothing")
        self.assertEqual(sense_of("a chair in the corner"), "nothing")
        self.assertEqual(sense_of("the weather is nice"), "nothing")
        self.assertEqual(sense_of("breakfast at dawn"), "nothing")

    def test_real_keywords_still_match_with_their_endings(self):
        self.assertEqual(sense_of("someone brought pizza"), "taste")
        self.assertEqual(sense_of("i am eating cake"), "taste")
        self.assertEqual(sense_of("the deadline looms"), "threat")
        self.assertEqual(sense_of("a swatter appeared"), "threat")
        self.assertEqual(sense_of("hi cutie"), "mate")
        self.assertEqual(sense_of("she loves dancing"), "mate")
        self.assertEqual(sense_of("running fast"), "wind")
        self.assertEqual(sense_of("turn on the ac"), "wind")
        self.assertEqual(sense_of("smelly socks"), "smell")


if __name__ == "__main__":
    unittest.main()
