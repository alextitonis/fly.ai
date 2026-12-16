"""Reporter merge radii: a scalar merge is every kind's radius, not only the named ones."""
from __future__ import annotations

import sys
from pathlib import Path

_DRONE = Path(__file__).resolve().parent.parent / "drone"
if str(_DRONE) not in sys.path:
    sys.path.insert(0, str(_DRONE))

from autonomy.core import Detection  # noqa: E402
from autonomy.report import Reporter  # noqa: E402


def _det(kind: str, x: float) -> Detection:
    return Detection(kind, x, 0.0, 0.9, 0.0, "test")


def test_scalar_merge_covers_kinds_merge_does_not_name():
    # "vehicle" is not in Reporter.MERGE. With merge=10 two sightings 9 m apart are
    # one find; before, the unnamed kind fell back to 4 m and split into two.
    rep = Reporter(None, merge=10.0)
    rep.add(_det("vehicle", 0.0))
    rep.add(_det("vehicle", 9.0))
    assert len(rep.finds) == 1
    assert rep.finds[0]["sightings"] == 2


def test_dict_merge_still_only_overrides_the_kinds_it_names():
    rep = Reporter(None, merge={"fire": 20.0})
    rep.add(_det("vehicle", 0.0))
    rep.add(_det("vehicle", 9.0))
    assert len(rep.finds) == 2          # unnamed kind keeps the 4 m default
    rep.add(_det("fire", 0.0))
    rep.add(_det("fire", 9.0))
    assert len([f for f in rep.finds if f["kind"] == "fire"]) == 1
