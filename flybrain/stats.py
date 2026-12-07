"""Shared statistics and paired-run helpers for flybrain notebooks.

Provides exact/Monte Carlo paired sign-flip tests, Holm and Benjamini-Hochberg
multiple-testing adjustments, Wilson binomial intervals, and seed-matched
stimulus/blank runs on a FlyBrain instance.
"""
from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class SignFlipResult:
    """Result of a paired two-sided sign-flip permutation test."""
    mean: float
    sd: float
    p: float
    min_p: float
    n: int
    exact: bool


def sign_flip(deltas, n_perm: int | None = None, *, seed: int = 0) -> SignFlipResult:
    """Two-sided paired sign-flip test on per-seed differences ``deltas``.

    Uses exact enumeration over all 2^n sign flips when ``n <= 16`` (and
    ``n_perm`` is None or at least ``2**n``), exploiting symmetry by fixing the
    first sign so 2^(n-1) unique pairs are evaluated. Above that, uses
    ``n_perm`` (default 65,536) Monte Carlo sign flips with the Phipson-Smyth
    ``(exceed + 1) / (n_perm + 1)`` p-value.

    Returns a ``SignFlipResult(mean, sd, p, min_p, n, exact)`` where ``sd`` is
    the sample standard deviation (``ddof=1``, or 0.0 for ``n == 1``) and
    ``min_p`` is the smallest two-sided p-value the test can reach for ``n``.
    """
    d = np.asarray(deltas, dtype=np.float64).ravel()
    d = d[np.isfinite(d)]
    n = int(d.size)
    if n == 0:
        raise ValueError("deltas must contain at least one finite value")

    mean = float(np.mean(d))
    sd = float(np.std(d, ddof=1)) if n > 1 else 0.0
    obs = abs(mean)
    tol = 1e-12 * max(1.0, float(np.sum(np.abs(d))) / n)

    use_exact = (n <= 16) and (n_perm is None or n_perm >= (1 << n))
    if use_exact:
        half = 1 << (n - 1)
        min_p = 1.0 / half
        if obs <= tol:
            return SignFlipResult(mean=mean, sd=sd, p=1.0, min_p=min_p, n=n, exact=True)
        # Fix sign of d[0] = +1; each row represents the {+s, -s} mirror pair.
        rest = d[1:]
        exceed = 0
        chunk = 8192
        bit_shifts = np.arange(n - 1, dtype=np.uint32)
        for start in range(0, half, chunk):
            stop = min(half, start + chunk)
            idx = np.arange(start, stop, dtype=np.uint32)[:, None]
            signs = np.where((idx >> bit_shifts) & 1, 1.0, -1.0)
            sums = d[0] + signs @ rest
            exceed += int(np.sum(np.abs(sums) / n >= obs - tol))
        p = float(min(1.0, exceed / half))
        return SignFlipResult(mean=mean, sd=sd, p=p, min_p=min_p, n=n, exact=True)

    draws = int(65536 if n_perm is None else n_perm)
    if draws <= 0:
        raise ValueError("n_perm must be positive")
    min_p = 1.0 / (draws + 1)
    if obs <= tol:
        return SignFlipResult(mean=mean, sd=sd, p=1.0, min_p=min_p, n=n, exact=False)

    rng = np.random.default_rng(seed)
    exceed = 0
    chunk = 8192
    for start in range(0, draws, chunk):
        m = min(chunk, draws - start)
        signs = rng.choice((-1.0, 1.0), size=(m, n))
        means = np.abs(signs @ d) / n
        exceed += int(np.sum(means >= obs - tol))
    p = float((exceed + 1) / (draws + 1))
    return SignFlipResult(mean=mean, sd=sd, p=p, min_p=min_p, n=n, exact=False)


def holm(pvals) -> np.ndarray:
    """Holm-Bonferroni step-down adjusted p-values returned in input order."""
    p = np.asarray(pvals, dtype=np.float64).ravel()
    m = int(p.size)
    if m == 0:
        return np.empty(0, dtype=np.float64)
    if np.any((p < 0.0) | (p > 1.0) | ~np.isfinite(p)):
        raise ValueError("pvals must be finite and in [0, 1]")
    order = np.argsort(p, kind="mergesort")
    ranked = p[order]
    adj_sorted = np.minimum(1.0, np.maximum.accumulate(ranked * np.arange(m, 0, -1)))
    out = np.empty(m, dtype=np.float64)
    out[order] = adj_sorted
    return out


def bh(pvals) -> np.ndarray:
    """Benjamini-Hochberg step-up adjusted p-values (q-values) in input order."""
    p = np.asarray(pvals, dtype=np.float64).ravel()
    m = int(p.size)
    if m == 0:
        return np.empty(0, dtype=np.float64)
    if np.any((p < 0.0) | (p > 1.0) | ~np.isfinite(p)):
        raise ValueError("pvals must be finite and in [0, 1]")
    order = np.argsort(p, kind="mergesort")
    ranked = p[order]
    scaled = ranked * (m / np.arange(1, m + 1, dtype=np.float64))
    adj_sorted = np.minimum(1.0, np.minimum.accumulate(scaled[::-1])[::-1])
    out = np.empty(m, dtype=np.float64)
    out[order] = adj_sorted
    return out


def wilson(k, n, z: float = 1.96) -> tuple[float, float] | tuple[np.ndarray, np.ndarray]:
    """Wilson score interval for ``k`` successes out of ``n`` binomial trials."""
    scalar = np.ndim(k) == 0 and np.ndim(n) == 0
    ka = np.asarray(k, dtype=np.float64)
    na = np.asarray(n, dtype=np.float64)
    if np.any(na <= 0) or np.any(ka < 0) or np.any(ka > na):
        raise ValueError("Require n > 0 and 0 <= k <= n")
    p = ka / na
    z2 = float(z) * float(z)
    denom = 1.0 + z2 / na
    center = (p + z2 / (2.0 * na)) / denom
    half = float(z) * np.sqrt(p * (1.0 - p) / na + z2 / (4.0 * na * na)) / denom
    lo = np.clip(center - half, 0.0, 1.0)
    hi = np.clip(center + half, 0.0, 1.0)
    if scalar:
        return float(lo), float(hi)
    return lo, hi


def _normalize_inject(spec, step_idx: int):
    if spec is None:
        return ()
    if callable(spec):
        spec = spec(step_idx)
        if spec is None:
            return ()
    if isinstance(spec, tuple) and len(spec) == 2 and not isinstance(spec[0], (tuple, list)):
        idx, amt = spec
        if len(idx) == 0 or (np.ndim(amt) == 0 and float(amt) == 0.0):
            return ()
        return [(idx, amt)]
    out = []
    for idx, amt in spec:
        if len(idx) == 0 or (np.ndim(amt) == 0 and float(amt) == 0.0):
            continue
        out.append((idx, amt))
    return out


def _run_condition(brain, spec, seeds: Sequence[int], steps: int, warm: int, readout) -> np.ndarray:
    batch = int(getattr(brain, "batch", 1))
    if readout is None:
        n_out = int(brain.n)
        slot = None
    else:
        readout_arr = np.asarray(readout, dtype=np.int64).ravel()
        n_out = int(readout_arr.size)
        slot = np.full(brain.n, -1, dtype=np.int64)
        slot[readout_arr] = np.arange(n_out, dtype=np.int64)

    win = float(steps) * float(brain.dt)
    chunks = []
    for seed in seeds:
        brain.reset(int(seed))
        for _ in range(warm):
            brain.step()
        counts = np.zeros((n_out, batch), dtype=np.int32)
        for t in range(steps):
            inject = _normalize_inject(spec, t)
            fired = brain.step(inject=inject)
            flies = [fired] if batch == 1 else fired
            for k, f in enumerate(flies):
                if len(f) == 0:
                    continue
                if slot is None:
                    counts[f, k] += 1
                else:
                    s = slot[f]
                    counts[s[s >= 0], k] += 1
        chunks.append(counts / win)
    return np.concatenate(chunks, axis=1)


def paired_runs(
    brain,
    stim,
    blank,
    seeds: Sequence[int],
    steps: int,
    *,
    warm: int = 0,
    readout=None,
) -> tuple[np.ndarray, np.ndarray]:
    """Run ``stim`` and ``blank`` at identical ``seeds`` on the same ``brain``.

    ``stim`` and ``blank`` may be ``None`` / empty (no injection), a single
    ``(indices, amount)`` pair, a sequence of ``(indices, amount)`` pairs, or a
    callable ``fn(step) -> inject`` evaluated at each stimulus step.

    Returns ``(stim_rates, blank_rates)`` in Hz with shape
    ``(n_readout, len(seeds) * brain.batch)`` so column ``i`` of ``stim_rates``
    and column ``i`` of ``blank_rates`` come from the exact same noise seed.
    """
    seeds = list(seeds)
    if not seeds:
        raise ValueError("seeds must be non-empty")
    if steps <= 0:
        raise ValueError("steps must be positive")
    if warm < 0:
        raise ValueError("warm must be non-negative")
    stim_rates = _run_condition(brain, stim, seeds, steps, warm, readout)
    blank_rates = _run_condition(brain, blank, seeds, steps, warm, readout)
    return stim_rates, blank_rates


__all__ = ["SignFlipResult", "sign_flip", "holm", "bh", "wilson", "paired_runs"]
