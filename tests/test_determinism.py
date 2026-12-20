"""Issue #95: the same seed must give the same spikes at any thread count.

Float32 addition is not associative, so the summation order decides the rounding. The default CPU
path scatters from the neurons that fired and splits the work by `numba.get_num_threads()`, so the
same seed gave different spikes on machines with different core counts.

`FlyBrain(..., deterministic=True)` sums each neuron's input row by row instead: one accumulator per
postsynaptic neuron, its incoming edges visited in the matrix's own ascending order. That order is a
property of the connectome, not of the thread count. It is also the order the default path already
uses at one thread, so the deterministic path replays an existing 1-thread trace exactly rather than
drifting away from it.

These tests run the deterministic path. The default path is unchanged by design, and the review that
asked for the opt-in measured it as the faster of the two.
"""
import os
import subprocess
import sys
import textwrap
from pathlib import Path

import numpy as np
import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]


def _order_sensitive_graph(n=400, per_neuron=40, seed=11):
    """A graph whose per-neuron weight sums depend on summation order: large and tiny float32
    magnitudes mixed, so reordering the additions changes the low bits."""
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


def _csr_of(indptr, indices, weights, n):
    """The same graph in canonical CSR: rows = postsynaptic, each row's indices ascending."""
    from scipy import sparse
    csc = sparse.csc_matrix((weights, indices, indptr), shape=(n, n))
    csr = csc.tocsr()
    csr.sum_duplicates()
    csr.sort_indices()
    return (np.ascontiguousarray(csr.indptr, np.int64),
            np.ascontiguousarray(csr.indices, np.int64),
            np.ascontiguousarray(csr.data, np.float32))


def _at_threads(counts, fn):
    numba = pytest.importorskip("numba")
    saved = numba.get_num_threads()
    try:
        out = []
        for c in counts:
            numba.set_num_threads(min(c, numba.config.NUMBA_NUM_THREADS))
            out.append(fn())
        return out
    finally:
        numba.set_num_threads(saved)


def test_deterministic_kernel_ignores_thread_count():
    """The reduction must not depend on how many threads numba happens to run."""
    pytest.importorskip("numba")
    from flybrain.brain import _propagate_csr

    n = 400
    csc = _order_sensitive_graph(n)
    csr = _csr_of(*csc, n)
    fired = np.sort(np.random.default_rng(5).choice(n, size=180, replace=False)).astype(np.int64)

    outputs = _at_threads((1, 2, 3, 4), lambda: _propagate_csr(*csr, fired, n).copy())

    base = outputs[0].view(np.uint32)
    differing = [int(np.count_nonzero(o.view(np.uint32) != base)) for o in outputs[1:]]
    assert differing == [0] * len(differing), (
        f"input current changed with the thread count: {differing} differing entries"
    )


def test_deterministic_reproduces_the_default_at_one_thread():
    """Opting in must not move the numbers: at one thread the two paths agree bit for bit."""
    pytest.importorskip("numba")
    from flybrain.brain import _propagate, _propagate_csr

    n = 400
    csc = _order_sensitive_graph(n)
    csr = _csr_of(*csc, n)
    fired = np.sort(np.random.default_rng(7).choice(n, size=150, replace=False)).astype(np.int64)

    default, deterministic = _at_threads(
        (1,),
        lambda: (_propagate(*csc, fired, n).copy(), _propagate_csr(*csr, fired, n).copy()),
    )[0]

    assert np.array_equal(default.view(np.uint32), deterministic.view(np.uint32)), (
        "the deterministic path must reproduce the old one-thread sum exactly"
    )


SUBPROCESS = textwrap.dedent(
    """
    import hashlib
    import sys
    import numpy as np
    from flybrain import FlyBrain

    data, threads, seed = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    import numba
    numba.set_num_threads(min(threads, numba.config.NUMBA_NUM_THREADS))

    brain = FlyBrain(data=data, device="cpu", seed=seed, deterministic=True)
    brain.noise_hz = 0.0
    drive = np.zeros(len(brain.visual), np.float32)
    drive[: len(drive) // 2] = 1.0
    digest = hashlib.sha256()
    spikes = 0
    for _ in range(40):
        fired = sorted(int(i) for i in brain.step(eye_drive=drive))
        spikes += len(fired)
        digest.update(",".join(map(str, fired)).encode() + b"\\n")
    print(f"{spikes} spikes {digest.hexdigest()}")
    """
)


@pytest.mark.parametrize("threads", [2, 4])
def test_same_seed_same_spikes_across_processes(brain_dir, threads):
    """Run the fixture brain in its own process per thread count, as a real machine would."""
    pytest.importorskip("numba")
    runs = []
    for t in (1, threads):
        env = dict(os.environ, NUMBA_NUM_THREADS=str(t),
                   PYTHONPATH=str(REPO_ROOT))     # the repo root, never wherever pytest was started
        out = subprocess.run(
            [sys.executable, "-c", SUBPROCESS, str(brain_dir), str(t), "64"],
            capture_output=True, text=True, env=env, check=True,
        )
        runs.append(out.stdout.strip().splitlines()[-1])
    assert runs[0] == runs[1], f"spikes differ between 1 and {threads} threads"


def test_rewire_reaches_a_deterministic_brain(brain_dir):
    """rewire() shuffles the CSC wiring; the deterministic path sums from a CSR
    snapshot taken at construction, so without a refresh the rewired control
    silently stays the real connectome."""
    from flybrain import FlyBrain
    from flytalk import rewire

    fired = np.arange(60, dtype=np.int64)
    det = FlyBrain(data=brain_dir, device="cpu", deterministic=True)
    before = det.synaptic_input(fired).copy()
    rewire(det, seed=3)
    after = det.synaptic_input(fired)
    assert not np.array_equal(before, after), "rewire did not change the deterministic input"

    default = FlyBrain(data=brain_dir, device="cpu")
    rewire(default, seed=3)
    np.testing.assert_allclose(after, default.synaptic_input(fired), atol=1e-6)


def test_refresh_csr_picks_up_manual_weight_edits(brain_dir):
    """Plasticity-style edits to brain.weights need the same refresh rewire does."""
    from conftest import A, B, INH
    from flybrain import FlyBrain

    brain = FlyBrain(data=brain_dir, device="cpu", deterministic=True)
    fired = np.array([A], dtype=np.int64)
    assert brain.synaptic_input(fired)[B, 0] == 0.5
    brain.weights[:] = 0
    brain.refresh_csr()
    assert brain.synaptic_input(fired)[B, 0] == 0.0


def test_duplicate_fired_counts_twice_on_both_cpu_paths(make_brain):
    """A neuron listed twice in `fired` drives its targets twice -- the same
    duplicate semantics stimulate()/inject already have -- on the default
    scatter path and on the deterministic row-wise path alike. The
    deterministic kernel used to collapse duplicates through a boolean flag,
    so opting into deterministic=True halved such an input."""
    from conftest import A, B, INH

    for deterministic in (False, True):
        brain = make_brain(noise=False, deterministic=deterministic)
        single = brain.synaptic_input(np.array([A], np.int64))
        double = brain.synaptic_input(np.array([A, A], np.int64))
        assert single[B, 0] == 0.5
        assert double[B, 0] == 1.0

    # Interleaved duplicates: A -> B is +0.5 and INH -> B is -0.5, so
    # [A, INH, A] nets +0.5 on both paths (the deterministic kernel sums in
    # edge order, the scatter in listing order; these dyadic weights are
    # exact either way, so this pins the value, not bit-equality in general).
    for deterministic in (False, True):
        brain = make_brain(noise=False, deterministic=deterministic)
        assert brain.synaptic_input(np.array([A, INH, A], np.int64))[B, 0] == 0.5
