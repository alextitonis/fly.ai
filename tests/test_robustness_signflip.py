from pathlib import Path
import sys

NOTEBOOKS_DIR = Path(__file__).resolve().parents[1] / "notebooks"
if str(NOTEBOOKS_DIR) not in sys.path:
    sys.path.insert(0, str(NOTEBOOKS_DIR))

from robustness.robustness_sims import signflip_p


def test_signflip_p_tiny_scale():
    # the tie tolerance is relative, so tiny differences are tested like large ones
    assert signflip_p([1e-12, 2e-12, 3e-12]) == 0.25
    assert signflip_p([-1e-12] * 5) == 2 / 32
    assert signflip_p([1, 2, 3]) == 0.25  # control, ordinary scale unchanged
