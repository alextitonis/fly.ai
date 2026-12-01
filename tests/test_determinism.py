"""Issue #95: the same seed must give the same spikes at any thread count.

Float32 addition is not associative, so the partial-sum split in `_propagate` decides the
rounding. When the split followed `numba.get_num_threads()`, the same seed produced different
spikes on machines with different core counts, and a neuron sitting at threshold could flip.
"""
import os
import subprocess
import sys
import textwrap

import numpy as np
import pytest


def _order_sensitive_graph(n=400, per_neuron=40, seed=11):
    """A CSC graph whose per-neuron weight sums depend on summation order: large and tiny
    float32 magnitudes mixed, so reordering the partial sums changes the low bits."""
    r = np.random.default_rng(seed)
    indptr, indices, weights = [0], [], []
    for _ in range(n):
        targets = r.choice(n, size=per_neuron, replace=False)
        vals = np.concatenate([
            r.choice([np.float32(1e8), np.float32(-1e8)], size=per_neuron // 2),
            r.choice([np.float32(1e-8), np.float32(3e-8)], size=per_neuron - per_neuron // 2),
        ]).astype(np.float32)
        r.shuffle(vals)
        indices.extend(targets.tolist())
        weights.extend(vals.tolist())
        indptr.append(len(indices))
    return (np.array(indptr, np.int64), np.array(indices, np.int64),
            np.array(weights, np.float32))


def test_propagate_ignores_thread_count():
    """The reduction must not depend on how many threads numba happens to run."""
    numba = pytest.importorskip("numba")
    from flybrain.brain import _propagate

    n = 400
    indptr, indices, weights = _order_sensitive_graph(n)
    fired = np.sort(np.random.default_rng(5).choice(n, size=180, replace=False)).astype(np.int64)

    saved = numba.get_num_threads()
    try:
        outputs = []
        for threads in (1, 2, 3, 4):
            numba.set_num_threads(min(threads, numba.config.NUMBA_NUM_THREADS))
            outputs.append(_propagate(indptr, indices, weights, fired, n).copy())
        base = outputs[0].view(np.uint32)
        differing = [int(np.count_nonzero(o.view(np.uint32) != base)) for o in outputs[1:]]
        assert differing == [0] * len(differing), (
            f"spikes' input current changed with the thread count: {differing} differing entries"
        )
    finally:
        numba.set_num_threads(saved)


SUBPROCESS = textwrap.dedent(
    """
    import sys
    import numpy as np
    from flybrain import FlyBrain

    data, threads, seed = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    import numba
    numba.set_num_threads(min(threads, numba.config.NUMBA_NUM_THREADS))

    brain = FlyBrain(data=data, device="cpu", seed=seed)
    brain.noise_hz = 0.0
    drive = np.zeros(len(brain.visual), np.float32)
    drive[: len(drive) // 2] = 1.0
    spikes = []
    for _ in range(40):
        spikes.append(sorted(brain.step(eye_drive=drive).tolist()))
    print(repr(spikes))
    """
)


@pytest.mark.parametrize("threads", [1, 2, 4])
def test_same_seed_same_spikes_across_processes(brain_dir, threads):
    """Run the fixture brain in its own process per thread count, as a real machine would."""
    pytest.importorskip("numba")
    env = dict(os.environ, NUMBA_NUM_THREADS=str(threads), PYTHONPATH=os.getcwd())
    runs = []
    for t in (1, threads):
        env_t = dict(env, NUMBA_NUM_THREADS=str(t))
        out = subprocess.run(
            [sys.executable, "-c", SUBPROCESS, str(brain_dir), str(t), "64"],
            capture_output=True, text=True, env=env_t, check=True,
        )
        runs.append(out.stdout.strip().splitlines()[-1])
    assert runs[0] == runs[1], f"spikes differ between 1 and {threads} threads"
