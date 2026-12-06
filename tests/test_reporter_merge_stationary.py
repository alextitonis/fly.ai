"""pytest tests/test_reporter_merge_stationary.py -q -- drone/autonomy/report.py: Reporter.add
merges a sighting into a find by distance to lx, ly, the last-seen point, for every kind
(issue #234).

The comment on the update line says lx, ly is "last seen, which a moving animal is compared
against" — but the comparison applied to every kind, including stationary ones. For fire the
merge radius is 8 m, so sightings at x = 0, 7, 14, 21, 28 (each within 8 m of the previous
one) all merged into a single find: it confirmed at the third sighting with a reported
position of x = 7, and ended as one find with 5 sightings spanning 28 m. The same chaining
collapsed a queue of people 2 m apart into one person.

The fix compares stationary kinds (fire, smoke, person) against the find's own position
(the running mean x, y) and keeps the last-seen comparison only for animal.
"""
from drone.autonomy.core import Detection
from drone.autonomy.report import Reporter


def _sighting(kind, x, t, y=0.0, confidence=0.9):
    return Detection(kind=kind, x=x, y=y, confidence=confidence, t=t, source="test")


def test_fire_chain_does_not_collapse_into_one_find():
    # On base, fires at 0/7/14/21/28 all merged into find 1 (5 sightings, mean x = 14).
    rep = Reporter()
    for i, x in enumerate([0, 7, 14, 21, 28]):
        rep.add(_sighting("fire", x, t=float(i)))
    assert len(rep.finds) == 3
    assert sorted(f["sightings"] for f in rep.finds) == [1, 2, 2]
    # no single find spans the 28 m chain: each find covers at most two adjacent fires
    assert max(f["sightings"] for f in rep.finds) == 2


def test_person_queue_does_not_collapse_into_one_person():
    # On base, people 2 m apart (merge radius 2.5 m) chained into a single person.
    rep = Reporter()
    for i, x in enumerate([0, 2, 4, 6]):
        rep.add(_sighting("person", x, t=float(i)))
    assert len(rep.finds) == 2
    assert sorted(f["sightings"] for f in rep.finds) == [2, 2]


def test_animal_chain_still_merges_into_one_moving_find():
    # A moving animal stepping 3 m at a time (merge radius 4 m) still tracks as one find.
    rep = Reporter()
    for i, x in enumerate([0, 3, 6, 9, 12]):
        rep.add(_sighting("animal", x, t=float(i)))
    assert len(rep.finds) == 1
    assert rep.finds[0]["sightings"] == 5
    assert rep.finds[0]["x"] == 6.0
    assert rep.finds[0]["lx"] == 12.0


def test_repeated_fire_at_one_spot_still_merges_and_confirms():
    rep = Reporter()
    for i in range(3):
        rep.add(_sighting("fire", 5.0, t=float(i)))
    assert len(rep.finds) == 1
    assert rep.finds[0]["sightings"] == 3
    assert rep.finds[0]["x"] == 5.0
    new = rep.take_new()
    assert len(new) == 1
    assert new[0]["kind"] == "fire"
    assert new[0]["x"] == 5.0
