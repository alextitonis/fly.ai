"""Trace.observe handles Python lists of spike indices on batch=1 and empty Python lists on any batch."""
import numpy as np
import pytest

from conftest import A, B
from flybrain import Trace


def test_trace_observe_single_fly_python_list_does_not_divide_by_spike_count(make_brain):
    brain = make_brain(batch=1)
    tr_mean = Trace(brain, idx=np.array([A, B]), aggregate="mean")
    assert tr_mean.observe([A, B]).tolist() == [1.0, 1.0]
    assert tr_mean.observe([]).tolist() == pytest.approx([tr_mean.decay, tr_mean.decay])

    tr_batch = Trace(brain, idx=np.array([A, B]), aggregate="batch")
    assert tr_batch.observe([A, B]).tolist() == [[1.0], [1.0]]
    np.testing.assert_allclose(tr_batch.observe([]), [[tr_batch.decay], [tr_batch.decay]])


def test_trace_observe_batched_empty_python_lists_and_wrong_fly_count(make_brain):
    brain = make_brain(batch=2)
    tr = Trace(brain, idx=np.array([A, B]), aggregate="mean")
    assert tr.observe([[A], []]).tolist() == [0.5, 0.0]
    assert tr.observe([[], []]).tolist() == pytest.approx([0.5 * tr.decay, 0.0])
    with pytest.raises(ValueError, match="expected spike lists for 2 flies"):
        tr.observe([[A]])
