import math
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from flyai_compute.specs import mlp, rastrigin, sphere  # noqa: E402


def test_valid_specs_unchanged():
    assert sphere(target=[1, -2, 0.5]) == {"builtin": "sphere", "target": [1, -2, 0.5]}
    assert sphere() == {"builtin": "sphere"}
    assert mlp([2, 24, 2]) == {"mlp": {"layers": [2, 24, 2], "activation": "relu", "loss": "xent"}}


@pytest.mark.parametrize("target", ["abc", [], [math.nan], [math.inf], [True], ["1"]])
def test_target_must_be_finite_numbers(target):
    with pytest.raises(ValueError):
        sphere(target=target)
    with pytest.raises(ValueError):
        rastrigin(target=target)


@pytest.mark.parametrize("layers", [[], [2], [2, 0], [2, -1], [2, 1.5], [2, True], "24"])
def test_mlp_layers_must_be_positive_sizes(layers):
    with pytest.raises(ValueError):
        mlp(layers)


def test_mlp_activation_and_loss_are_the_documented_ones():
    with pytest.raises(ValueError):
        mlp([2, 3], activation="sigmoid")
    with pytest.raises(ValueError):
        mlp([2, 3], loss="huber")
