"""pytest tests/test_report.py -q -- drone/autonomy/report.py: a fire that starts
again at a spot already reported must be reported again (issue #190).

Reporter.add merges a sighting into an existing find of the same kind within
the merge radius, with no check on how long ago that find was last seen, and
emits only on the exact crossing `sightings == confirm`. So a find emits once
in the Reporter's lifetime: a fire confirmed and reported, gone out, and
restarted at the same spot hours later merges into the old entry, `sightings`
runs past `confirm`, the `==` never fires again, and nothing reaches take_new(),
the radio, or the docking hand-off. The mission keeps one Reporter across
charge cycles, so this is a real lost report.

No SITL or hardware: Reporter is a pure calculation over Detection values.
"""
from drone.autonomy.core import Detection
from drone.autonomy.report import Reporter


def _burst(r, t0, x=10.0, y=10.0):
    for i in range(3):
        r.add(Detection(kind="fire", x=x, y=y, confidence=0.9, t=float(t0 + i), source="test"))


def test_second_burst_after_gap_emits_again():
    # On unpatched code this emits 0: the second burst merges into the old
    # entry (sightings 6, first_t 0) and the == confirm crossing never fires.
    r = Reporter()
    _burst(r, 0)
    assert len(r.take_new()) == 1
    _burst(r, 100000)
    new = r.take_new()
    assert len(new) == 1
    assert new[0]["first_t"] == 100000.0
    assert new[0]["sightings"] == 3


def test_bursts_within_gap_still_merge():
    r = Reporter()
    _burst(r, 0)
    assert len(r.take_new()) == 1
    _burst(r, 10)
    assert r.take_new() == []
    assert len(r.finds) == 1
    assert r.finds[0]["sightings"] == 6


def test_different_spot_is_a_separate_find():
    r = Reporter()
    _burst(r, 0)
    _burst(r, 0, x=100.0, y=100.0)
    assert len(r.take_new()) == 2
