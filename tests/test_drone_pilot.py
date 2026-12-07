"""pytest tests/test_drone_pilot.py -q -- pilot.Senses: a pillar leaving the
camera's view must not make the next pillar in line report a false loom."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "drone"))

from pilot import Senses  # noqa: E402
from sim import Thing  # noqa: E402


def _pillar(bearing, distance, size):
    return Thing("pillar", bearing, distance, size)


def test_pillar_leaving_view_reports_no_loom_for_the_survivor(make_brain):
    senses = Senses(make_brain(noise=False))
    senses.inject([_pillar(-0.5, 5.0, 0.05), _pillar(0.5, 1.5, 0.20)])
    assert senses.last["loomL"] == 0.0
    assert senses.last["loomR"] == 0.0
    # The left pillar leaves the 320-degree view; the right one did not move
    # or grow at all, so no loom may be reported for it.
    senses.inject([_pillar(0.5, 1.5, 0.20)])
    assert senses.last["loomL"] == 0.0
    assert senses.last["loomR"] == 0.0


def test_a_pillar_entering_view_reports_no_loom_either(make_brain):
    senses = Senses(make_brain(noise=False))
    senses.inject([_pillar(0.5, 1.5, 0.20)])
    # A second, bigger pillar enters the view ahead of it in list order,
    # pushing the first pillar one index down. Neither pillar grew, so no
    # loom may be reported for either.
    senses.inject([_pillar(-0.5, 5.0, 0.30), _pillar(0.5, 1.5, 0.20)])
    assert senses.last["loomL"] == 0.0
    assert senses.last["loomR"] == 0.0


def test_a_pillar_that_really_grows_still_reports_loom(make_brain):
    senses = Senses(make_brain(noise=False))
    senses.inject([_pillar(0.5, 1.5, 0.10)])
    senses.inject([_pillar(0.5, 1.5, 0.20)])
    assert senses.last["loomL"] > 0.0


def test_a_predecessor_is_claimed_only_once(make_brain):
    senses = Senses(make_brain(noise=False))
    senses.inject([_pillar(0.5, 1.5, 0.20)])
    # Two pillars now sit within 0.1 rad of the one previous pillar. The
    # first claims it (same size, no growth); the second is a newcomer, so
    # it must not compare against that same previous size and report loom
    # for growth it never had.
    senses.inject([_pillar(0.45, 1.5, 0.20), _pillar(0.55, 1.5, 0.30)])
    assert senses.last["loomL"] == 0.0
    assert senses.last["loomR"] == 0.0
