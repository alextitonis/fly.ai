import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "flap"))
import sweep  # noqa: E402


def test_plain_name_stays_in_results():
    assert sweep.results_path("grid2") == sweep.OUT / "grid2.json"


@pytest.mark.parametrize("name", ["", ".", "..", "../eval", "../../docs/x", "a/b", "a\\b", "/tmp/x"])
def test_path_like_name_is_refused(name):
    with pytest.raises(SystemExit):
        sweep.results_path(name)
