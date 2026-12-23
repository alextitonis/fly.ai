"""A scalar Reporter merge radius is the radius for every kind, named in MERGE or not."""
from __future__ import annotations

import sys
from pathlib import Path

_DRONE = Path(__file__).resolve().parent.parent / "drone"
if str(_DRONE) not in sys.path:
    sys.path.insert(0, str(_DRONE))

from autonomy.core import Detection  # noqa: E402
from autonomy.report import Reporter  # noqa: E402


def _sight(rep: Reporter, kind: str, x: float, t: float) -> None:
    rep.add(Detection(kind, x, 0.0, 0.9, t, "test"))


def test_scalar_merge_radius_covers_kinds_merge_does_not_name():
    # Detection.kind is open-ended ("fire", "smoke", "person", "animal", ...):
    # merge=10.0 must merge two vehicle sightings 9 m apart, exactly as it
    # merges two fire sightings 9 m apart, not fall back to a hard-coded 4 m.
    for kind in ("fire", "vehicle"):
        rep = Reporter(None, merge=10.0)
        _sight(rep, kind, 0.0, 0.0)
        _sight(rep, kind, 9.0, 1.0)
        assert len(rep.finds) == 1, kind
        assert rep.finds[0]["sightings"] == 2, kind


def test_scalar_merge_radius_still_separates_beyond_the_radius():
    rep = Reporter(None, merge=10.0)
    _sight(rep, "vehicle", 0.0, 0.0)
    _sight(rep, "vehicle", 11.0, 1.0)
    assert len(rep.finds) == 2


def test_dict_merge_still_only_overrides_the_kinds_it_names():
    # A dict names only the kinds it changes (#239): an unnamed kind keeps
    # the 4 m default, so vehicle sightings 9 m apart stay two finds.
    rep = Reporter(None, merge={"fire": 10.0})
    _sight(rep, "vehicle", 0.0, 0.0)
    _sight(rep, "vehicle", 9.0, 1.0)
    assert len(rep.finds) == 2
    rep = Reporter(None, merge={"fire": 10.0})
    _sight(rep, "fire", 0.0, 0.0)
    _sight(rep, "fire", 9.0, 1.0)
    assert len(rep.finds) == 1


def test_no_merge_argument_keeps_the_default_radius_for_unnamed_kinds():
    rep = Reporter(None)
    _sight(rep, "vehicle", 0.0, 0.0)
    _sight(rep, "vehicle", 3.0, 1.0)
    assert len(rep.finds) == 1
    rep = Reporter(None)
    _sight(rep, "vehicle", 0.0, 0.0)
    _sight(rep, "vehicle", 9.0, 1.0)
    assert len(rep.finds) == 2
