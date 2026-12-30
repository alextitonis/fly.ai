"""The colour experiment relies on stronger APL inhibition to keep Kenyon cells sparse."""
import sys
from pathlib import Path

import pytest

from conftest import B, INH

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "drone"))

from imprint import Colours  # noqa: E402


@pytest.mark.parametrize("deterministic", [False, True])
def test_apl_gain_suppresses_a_visual_kenyon_cell(make_brain, deterministic):
    brain = make_brain(batch=2, noise=False, deterministic=deterministic)
    # Use the fixture's inhibitory synapse (-0.5) as the APL -> KC connection.
    brain.cell_type[INH] = "APL"
    brain.cell_type[B] = "KCg-d"
    Colours(brain)

    # Only the first fly spikes in APL. A 3 V drive overcomes normal inhibition
    # (1.5 V), but not the colour experiment's fourfold inhibition (6 V).
    brain.step(inject=[([INH], [1.5, 0.0])])
    inhibited, control = brain.step(inject=[([B], 3.0)])
    assert B in control
    assert B not in inhibited
