"""pytest tests/test_drone_follow.py -q -- follow.FollowSenses: a pillar
predecessor matched by bearing must be claimed only once per step, so a
newcomer pillar near it cannot report loom growth it never had."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "drone"))

from follow import FollowSenses  # noqa: E402
from sim import Thing  # noqa: E402


def _pillar(bearing, distance, size):
    return Thing("pillar", bearing, distance, size)


def test_a_pillar_predecessor_is_claimed_only_once(make_brain):
    senses = FollowSenses(make_brain(noise=False))
    senses.inject([_pillar(0.5, 1.5, 0.20)], match_pillars=True)
    assert senses.last["loomL"] == 0.0
    # Two pillars now sit within 0.1 rad of the one previous pillar. The
    # first claims it (same size, no growth); the second is a newcomer, so
    # it must not compare against that same previous size and report loom
    # for growth it never had.
    senses.inject([_pillar(0.45, 1.5, 0.20), _pillar(0.55, 1.5, 0.30)], match_pillars=True)
    assert senses.last["loomL"] == 0.0


def test_a_pillar_that_really_grows_still_reports_loom(make_brain):
    senses = FollowSenses(make_brain(noise=False))
    senses.inject([_pillar(0.5, 1.5, 0.20)], match_pillars=True)
    senses.inject([_pillar(0.5, 1.5, 0.30)], match_pillars=True)
    assert senses.last["loomL"] > 0.0
