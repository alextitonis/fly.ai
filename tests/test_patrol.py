"""Route geometry and progress without the simulator."""

import numpy as np
import pytest

from drone.autonomy.patrol import Lawnmower


@pytest.mark.parametrize(
    ("y0", "y1", "row_y"),
    [(0, 1, 0.5), (2, 0, 1), (0, 3, 2)],
    ids=["below-half-swath", "exactly-half-swath-reversed", "standard-row"],
)
def test_single_row_patrol_runs_from_start_to_finish(y0, y1, row_y):
    route = Lawnmower(1, y0, 3, y1, swath=4, loop=False)

    assert route.progress == 0
    start = np.array([1, row_y])
    end = np.array([3, row_y])
    np.testing.assert_array_equal(route.goal(), start)

    route.advance(start, reach=0.1)
    assert route.progress == 0.5
    np.testing.assert_array_equal(route.goal(), end)

    route.advance(end, reach=0.1)
    assert route.progress == 1
    assert route.goal() is None
