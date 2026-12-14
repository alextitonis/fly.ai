"""Statistics shared by the notebooks: paired sign-flip tests, Holm / BH, Wilson intervals, matched blanks.

    from flybrain.stats import sign_flip, holm, bh, wilson, paired_runs

    r = sign_flip(stim_rate - blank_rate)       # one value per seed: exact paired test across seeds
    r.mean, r.sd, r.p, r.p_min                  # p_min: the smallest p this n can reach (2 / 2**n)
    p_holm = holm(all_p)                        # primary correction over the whole family
    q_bh = bh(all_p)                            # secondary
    lo, hi = wilson(k, n)                       # 95% interval for k successes out of n

The rules these follow come from the merged notebooks (`resting_regimes.ipynb` section 6 and
`heading_bump.ipynb` section 1): the unit of replication is the seed, every condition is compared with a
matched blank on the same seed, tests are exact paired sign-flip tests, Holm is applied across the whole
family of tests and BH is reported alongside it.

Only NumPy is used.
"""
from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import Sequence

import numpy as np

__all__ = ["SignFlip", "sign_flip", "holm", "bh", "wilson", "settled", "PairedRuns", "paired_runs",
           "EXACT_MAX_N", "SETTLED_TOL"]

EXACT_MAX_N = 16
"""Largest number of nonzero differences enumerated exactly (2**16 = 65,536 sign patterns)."""

DEFAULT_N_PERM = 99_999
"""Monte Carlo sign patterns drawn above EXACT_MAX_N when n_perm is not given: p resolution 1e-5."""

SETTLED_TOL = (0.25, 0.20)
"""Settled rule (#103): |last third - first third| <= max(0.25 Hz, 20% of the mean)."""


@dataclass(frozen=True)
class SignFlip:
    """Result of a paired sign-flip test.

    mean, sd: mean and SD (ddof=1) of the finite differences (sd is NaN for n < 2).
    p: two-sided p-value. NaN when there is nothing to test (n = 0).
    p_min: the smallest p this test could have returned for these data: 2 / 2**n_nonzero when exact
        (zero differences carry no sign, so they do not count), 1 / (n_perm + 1) for Monte Carlo.
    n: number of differences used (NaN entries are dropped).
    exact: True if every sign pattern was enumerated.
    n_nonzero: how many of the n differences are not zero (the n that sets p_min).
    """
    mean: float
    sd: float
    p: float
    p_min: float
    n: int
    exact: bool
    n_nonzero: int = 0


def sign_flip(deltas: Sequence[float] | np.ndarray, n_perm: int | None = None, seed: int = 0) -> SignFlip:
    """Two-sided paired sign-flip (permutation) test of mean(deltas) = 0.

    deltas: one paired difference per unit of replication (per seed: stimulus - matched blank).
    NaN values are dropped (a missing seed); +-inf raises ValueError (a numerical blow-up, not a value to
    test). Under the null each difference is equally likely to have either sign,
    so the p-value is the fraction of the 2**n sign patterns whose |sum| is at least the observed |sum|
    (the observed pattern included).

    Zeros: a zero difference is the same under either sign, so it is left out of the enumeration. This
    gives exactly the same p as enumerating it too, and makes p_min honest: with z zeros among n values the
    smallest reachable p is 2 / 2**(n - z). All differences zero gives p = 1.

    n = 0 gives p = NaN (no test); n = 1 gives p = 1 (both sign patterns have the same |sum|).

    Up to EXACT_MAX_N (16) nonzero differences every pattern is enumerated (n_perm is then ignored).
    Above that, n_perm random patterns (default 99,999) are drawn with np.random.default_rng(seed) and
    p = (k + 1) / (n_perm + 1), where k counts drawn patterns at least as extreme; the observed pattern is
    the +1, so p is never 0, and p = p_min means p <= p_min.
    """
    d = np.asarray(deltas, dtype=float).ravel()
    if np.isinf(d).any():
        raise ValueError("deltas contain inf")
    d = d[~np.isnan(d)]
    n = int(d.size)
    mean = float(d.mean()) if n else float("nan")
    sd = float(d.std(ddof=1)) if n > 1 else float("nan")
    if n == 0:
        return SignFlip(mean, sd, float("nan"), float("nan"), 0, True, 0)
    nz = d[d != 0]
    m = int(nz.size)
    if m == 0:
        return SignFlip(mean, sd, 1.0, 1.0, n, True, 0)
    obs = abs(float(nz.sum()))
    tol = 1e-9 * float(np.abs(nz).sum())     # relative: ties up to float rounding count as "as extreme"
    if m <= EXACT_MAX_N:
        bits = (np.arange(2 ** m, dtype=np.int64)[:, None] >> np.arange(m)) & 1
        sums = (1 - 2 * bits).astype(float) @ nz
        p = float(np.count_nonzero(np.abs(sums) >= obs - tol)) / 2 ** m
        return SignFlip(mean, sd, p, 2.0 / 2 ** m, n, True, m)
    n_perm = DEFAULT_N_PERM if n_perm is None else int(n_perm)
    if n_perm < 1:
        raise ValueError(f"n_perm must be at least 1, not {n_perm}")
    rng = np.random.default_rng(seed)
    k, done, chunk = 0, 0, max(1, 2 ** 20 // m)
    while done < n_perm:
        c = min(chunk, n_perm - done)
        signs = 1 - 2 * rng.integers(0, 2, size=(c, m), dtype=np.int8)
        k += int(np.count_nonzero(np.abs(signs @ nz) >= obs - tol))
        done += c
    return SignFlip(mean, sd, (k + 1) / (n_perm + 1), 1.0 / (n_perm + 1), n, False, m)


def _adjust(pvals, step_up: bool) -> np.ndarray:
    p = np.asarray(pvals, dtype=float)
    shape = p.shape
    p = p.ravel()
    if np.any((p < 0) | (p > 1)):
        raise ValueError("p-values must lie in [0, 1]")
    out = np.full(p.shape, np.nan)
    ok = np.flatnonzero(~np.isnan(p))
    m = ok.size
    if m == 0:
        return out.reshape(shape)
    order = ok[np.argsort(p[ok], kind="stable")]
    ps = p[order]
    rank = np.arange(1, m + 1)
    if step_up:            # Benjamini-Hochberg: q_(i) = min_{j >= i} m p_(j) / j
        adj = np.minimum.accumulate((ps * m / rank)[::-1])[::-1]
    else:                  # Holm: p_(i) = max_{j <= i} (m - j + 1) p_(j)
        adj = np.maximum.accumulate((m - rank + 1) * ps)
    out[order] = np.minimum(adj, 1.0)
    return out.reshape(shape)


def holm(pvals: Sequence[float] | np.ndarray) -> np.ndarray:
    """Holm-Bonferroni adjusted p-values (family-wise error), in input order.

    NaN entries are not tests: they stay NaN and do not count towards the family size m.
    The adjusted values are monotone in the raw p-values and capped at 1.
    """
    return _adjust(pvals, step_up=False)


def bh(pvals: Sequence[float] | np.ndarray) -> np.ndarray:
    """Benjamini-Hochberg adjusted p-values (q-values, false discovery rate), in input order.

    NaN entries stay NaN and do not count towards m. Monotone in the raw p-values and capped at 1.
    """
    return _adjust(pvals, step_up=True)


def wilson(k, n, z: float = 1.96) -> tuple:
    """Wilson score interval (lo, hi) for k successes out of n trials.

    k and n may be numbers or arrays (broadcast together). n = 0 gives (NaN, NaN). The bounds are clipped
    to [0, 1], so k = 0 gives lo = 0 and k = n gives hi = 1 exactly.
    """
    if not z > 0:
        raise ValueError(f"z must be positive, not {z}")
    k = np.asarray(k, dtype=float)
    n = np.asarray(n, dtype=float)
    if np.any(n < 0) or np.any(k < 0) or np.any(k > n):
        raise ValueError("need 0 <= k <= n")
    with np.errstate(invalid="ignore", divide="ignore"):
        p = k / n
        d = 1 + z * z / n
        c = (p + z * z / (2 * n)) / d
        h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
        lo, hi = np.clip(c - h, 0.0, 1.0), np.clip(c + h, 0.0, 1.0)
    lo = np.where(k == 0, 0.0, lo)
    hi = np.where(k == n, 1.0, hi)
    lo, hi = np.where(n == 0, np.nan, lo), np.where(n == 0, np.nan, hi)
    if lo.ndim == 0:
        return float(lo), float(hi)
    return lo, hi


def settled(first, last, mean, tol: tuple[float, float] = SETTLED_TOL):
    """The #103 settled rule: |last third - first third| <= max(tol[0] Hz, tol[1] * mean)."""
    first, last, mean = (np.asarray(x, dtype=float) for x in (first, last, mean))
    return np.abs(last - first) <= np.maximum(tol[0], tol[1] * mean)


@dataclass(frozen=True)
class PairedRuns:
    """Output of paired_runs.

    stim, blank: (len(seeds), len(cells)) rate in Hz of each read-out cell over the run, mean over the
        brain.batch flies of each seed.
    settled: (len(seeds),) the #103 settled rule on the blank run, applied to the whole-brain mean rate and,
        if cells were given, to the read-out cells' mean rate (both must pass).
    seeds, cells: what was run and read out.
    settle_steps, steps: steps of silent settle and of each run.
    """
    stim: np.ndarray
    blank: np.ndarray
    settled: np.ndarray
    seeds: np.ndarray
    cells: np.ndarray
    settle_steps: int
    steps: int

    @property
    def delta(self) -> np.ndarray:
        """stim - blank, per seed and cell."""
        return self.stim - self.blank


def _snapshot(brain) -> dict:
    ls = brain.last_spike
    return dict(v=brain.v.copy(), fired=brain.fired.copy(), steps=brain.steps, rng=copy.deepcopy(brain.rng),
                last_spike=None if ls is None else ls.copy())


def _restore(brain, s: dict) -> None:
    brain.v, brain.fired, brain.steps = s["v"].copy(), s["fired"].copy(), s["steps"]
    brain.rng = copy.deepcopy(s["rng"])
    brain.last_spike = None if s["last_spike"] is None else s["last_spike"].copy()


def _run(brain, inject, steps: int, cells: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Spike counts of `cells` (len(cells), batch), and spikes per step (steps, batch) of the whole brain
    and of the unique neurons in `cells`."""
    B, n = brain.batch, brain.n
    uniq, inv = np.unique(cells, return_inverse=True)
    slot = np.full(n, -1)
    slot[uniq] = np.arange(len(uniq))
    counts = np.zeros((len(uniq), B), np.int64)
    brain_total = np.zeros((steps, B), np.int64)
    readout_total = np.zeros((steps, B), np.int64)
    for t in range(steps):
        fired = brain.step(inject=inject)
        if B == 1:
            fired = [fired]
        for k, f in enumerate(fired):
            brain_total[t, k] = len(f)
            s = slot[f]
            s = s[s >= 0]
            counts[:, k] += np.bincount(s, minlength=len(uniq))
            readout_total[t, k] = len(s)
    return counts[inv], brain_total, readout_total


def paired_runs(brain, stim, blank, seeds: Sequence[int], steps: int, settle_s: float = 3.0,
                cells: np.ndarray | None = None) -> PairedRuns:
    """Run a stimulus and its matched blank on the same brain and the same seeds.

    stim, blank: injection lists in the form `FlyBrain.step(inject=...)` takes, [(cell indices, volts), ...],
        added on every step of the run (`[]` = nothing injected). The blank is usually `[]`; it can also be
        a baseline drive (for example a driver alone, with `stim` = driver + inhibitor).
    seeds: one `brain.reset(seed)` per seed. Each seed runs `brain.batch` flies side by side (set batch= when
        the brain is made), and rates are averaged over them, so the unit of replication is the seed.
    steps: length of each run in steps of brain.dt.
    settle_s: seconds of silent settle after reset (rounded to whole steps of brain.dt).
    cells: neurons to read out, as indices or a boolean mask over all neurons (default: every neuron).

    Per seed: reset(seed), settle with no input, copy the settled state, run the stimulus, restore the copy,
    run the blank. `step()` draws its noise as one rng.random((n, batch)) per step whatever is injected, so
    the stimulus and blank runs see the same noise and differ only by the injection: an empty stimulus
    gives exactly the blank's rates. Conventions from `notebooks/heading_bump.ipynb` section 1 (injection
    as in `antennal_grooming.ipynb` / `grooming_silencing.ipynb`, seeds with batch= as in
    `resting_regimes.ipynb`, settle-and-copy as in `resting_regimes.ipynb` section 3).

    The brain's state (voltages, last spikes, step count, noise generator: everything `FlyBrain.reset()`
    sets) is restored on return, so the call leaves the brain as it found it. Parameters are not touched.
    Tested on the CPU path; on CUDA the noise generator is copied with copy.deepcopy, which is untested.
    """
    seeds = np.asarray(list(seeds), dtype=np.int64)
    steps = int(steps)
    if steps < 3:
        raise ValueError("steps must be at least 3 (the settled rule compares thirds of the run)")
    # settle_s must be one real number: a bool, a string, None, or a
    # multi-element array used to die inside np.isfinite (or, for True,
    # be silently read as 1s) instead of getting this ValueError.
    if isinstance(settle_s, (bool, str, bytes)) or np.ndim(settle_s) != 0 \
            or np.asarray(settle_s).dtype == bool:
        raise ValueError(f"settle_s must be a finite number >= 0, not {settle_s}")
    try:
        settle_s = float(settle_s)
    except (TypeError, ValueError, OverflowError):
        raise ValueError(f"settle_s must be a finite number >= 0, not {settle_s}") from None
    if not np.isfinite(settle_s) or settle_s < 0:
        raise ValueError(f"settle_s must be a finite number >= 0, not {settle_s}")
    settle_steps = int(round(settle_s / brain.dt))
    all_cells = cells is None
    if all_cells:
        cells = np.arange(brain.n)
    else:
        cells = np.asarray(cells)
        if cells.dtype == bool:
            if cells.shape != (brain.n,):
                raise ValueError(f"a boolean cells mask must have one entry per neuron ({brain.n}), got shape {cells.shape}")
            cells = np.flatnonzero(cells)
        cells = cells.ravel()
        # Validate before the int64 cast: the cast truncates float cells
        # (1.9 read neuron 1) and dies cryptically on NaN/inf, so the
        # range check below only ever saw already-truncated integers.
        if cells.size and not np.issubdtype(cells.dtype, np.integer):
            if not np.issubdtype(cells.dtype, np.floating):
                raise ValueError(f"cells must name neurons in [0, {brain.n}) with integer indices, got dtype {cells.dtype}")
            if not np.isfinite(cells).all() \
                    or not np.equal(cells, np.floor(cells)).all():
                raise ValueError(f"cells must name neurons in [0, {brain.n}) with integer indices, got {cells.min()}..{cells.max()}")
        cells = cells.astype(np.int64)
    if cells.size == 0:
        raise ValueError("cells is empty")
    if not all_cells and (cells.min() < 0 or cells.max() >= brain.n):
        raise ValueError(f"cells must name neurons in [0, {brain.n}), got {cells.min()}..{cells.max()}")
    n_unique = brain.n if all_cells else int(np.unique(cells).size)
    stim, blank = list(stim), list(blank)
    window = steps * brain.dt
    third = steps // 3

    saved = _snapshot(brain)
    try:
        r_stim = np.empty((len(seeds), len(cells)))
        r_blank = np.empty((len(seeds), len(cells)))
        ok = np.empty(len(seeds), bool)
        for i, seed in enumerate(seeds):
            brain.reset(int(seed))
            for _ in range(settle_steps):
                brain.step()
            snap = _snapshot(brain)
            c_stim, _, _ = _run(brain, stim, steps, cells)
            _restore(brain, snap)
            c_blank, tot, tot_cells = _run(brain, blank, steps, cells)
            r_stim[i] = (c_stim / window).mean(axis=1)
            r_blank[i] = (c_blank / window).mean(axis=1)
            checks = [(tot, brain.n)] + ([] if all_cells else [(tot_cells, n_unique)])
            good = True
            for t, size in checks:
                hz = t.mean(axis=1) / size / brain.dt            # mean rate per neuron, per step, Hz
                good &= bool(settled(hz[:third].mean(), hz[-third:].mean(), hz.mean()))
            ok[i] = good
    finally:
        _restore(brain, saved)
    return PairedRuns(r_stim, r_blank, ok, seeds, cells, settle_steps, steps)
