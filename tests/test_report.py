"""Reporter must report a fire that starts again at an already-reported spot (#190).

`add` merged by place with no expiry and emitted only at exactly `confirm`
sightings, so a second burst at the same spot hours later merged into the old
entry, ran past `confirm` without emitting, and nothing reached the radio or
the docking hand-off. A find not seen for `stale` seconds is over; a later
sighting there is a new incident that can confirm and emit again.
"""
from drone.autonomy.core import Detection
from drone.autonomy.report import Reporter


def _burst(r, t0, n=3, x=10.0, y=10.0, kind="fire"):
    for i in range(n):
        r.add(Detection(kind, x, y, 0.9, float(t0 + i), "test"))


def test_second_burst_after_gap_reports_again():
    r = Reporter()
    _burst(r, 0)
    first = r.take_new()
    assert len(first) == 1
    assert first[0]["sightings"] == 3 and first[0]["first_t"] == 0
    _burst(r, 100000)
    second = r.take_new()
    assert len(second) == 1
    assert second[0]["sightings"] == 3
    assert second[0]["first_t"] == 100000
    assert second[0]["id"] != first[0]["id"]
    assert len(r.finds) == 2


def test_burst_within_gap_still_merges():
    """Sightings minutes apart are the same incident: one find, one emission."""
    r = Reporter()
    _burst(r, 0)
    assert len(r.take_new()) == 1
    _burst(r, 60)  # 60 s after the last sighting: well inside the 600 s stale window
    assert r.take_new() == []
    assert len(r.finds) == 1
    assert r.finds[0]["sightings"] == 6


def test_gap_at_boundary():
    """Exactly `stale` seconds since the last sighting still merges; one second past it does not."""
    r = Reporter(stale=600.0)
    _burst(r, 0)  # last sighting at t=2
    assert len(r.take_new()) == 1
    r.add(Detection("fire", 10.0, 10.0, 0.9, 602.0, "test"))  # 600 s after last_t
    assert r.take_new() == []
    assert r.finds[0]["sightings"] == 4
    r2 = Reporter(stale=600.0)
    _burst(r2, 0)
    assert len(r2.take_new()) == 1
    _burst(r2, 603)  # first sighting 601 s after last_t
    assert len(r2.take_new()) == 1
    assert len(r2.finds) == 2


def test_stale_none_never_expires():
    """stale=None keeps the old behaviour: a late burst merges and never re-emits."""
    r = Reporter(stale=None)
    _burst(r, 0)
    assert len(r.take_new()) == 1
    _burst(r, 100000)
    assert r.take_new() == []
    assert len(r.finds) == 1 and r.finds[0]["sightings"] == 6


def test_other_kinds_unaffected_within_gap():
    """A person seen again minutes later at the same spot is still the same find."""
    r = Reporter()
    _burst(r, 0, kind="person", x=5.0, y=5.0)
    assert len(r.take_new()) == 1
    _burst(r, 120, kind="person", x=5.0, y=5.0)
    assert r.take_new() == []
    assert r.finds[0]["sightings"] == 6
