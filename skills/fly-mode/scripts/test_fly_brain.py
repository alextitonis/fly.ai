"""sense_of: a keyword buried in a longer word is not a sense the fly felt."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from fly_brain import sense_of  # noqa: E402


def test_keyword_inside_a_longer_word_is_not_a_sense():
    assert sense_of("taxi to the airport") == "nothing"   # tax / air
    assert sense_of("a petal fell") == "nothing"          # pet
    assert sense_of("facebook post") == "nothing"         # face
    assert sense_of("fantasy novel") == "nothing"         # fan
    assert sense_of("update") == "nothing"                # date (#516)
    assert sense_of("great") == "nothing"                 # eat (#516)


def test_plain_inflections_still_count():
    assert sense_of("eating") == "taste"
    assert sense_of("a killer deadline") == "threat"
    assert sense_of("failure") == "threat"
    assert sense_of("dangerous") == "threat"
    assert sense_of("windy") == "wind"
    assert sense_of("pizza") == "taste"
