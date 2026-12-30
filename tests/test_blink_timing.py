"""A 0.2 s lamp bit lasts exactly two 10 Hz frames or five 25 Hz frames."""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "drone"))

from autonomy.blink import CODE, BlinkReader, ForwardCamera, blink_on, paint_lamp  # noqa: E402


@pytest.mark.parametrize("fps", [10, 25])
def test_whole_bits_across_code_periods(fps):
    expected = np.repeat(CODE * 3, fps // 5)
    actual = [blink_on(i / fps) for i in range(len(expected))]
    np.testing.assert_array_equal(actual, expected)


def test_clean_lamp_matches_the_reader_template_throughout_second_period():
    reader = BlinkReader(ForwardCamera(80, 60))
    period = np.repeat(CODE, 5)
    for i, lit in enumerate(np.tile(period, 2)):
        frame = np.zeros((60, 80), np.uint8)
        if lit:
            paint_lamp(frame, 40, 30, 4)
        locks = reader.observe(frame, i / 25)
        if i >= len(period):
            assert len(locks) == 1
            assert locks[0].score == pytest.approx(1.0)
