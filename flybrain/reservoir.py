"""Generic reservoir computing on the fly connectome.

    input -> encoder -> fly brain (frozen) -> trace -> trained readout -> output

`flybrain.FlyBrain` is never trained: its weights come straight from the connectome.
This module is everything task-agnostic around it:

  * `Trace` turns the neurons that fire each step into a decaying feature vector,
    for any neuron population you name (a cell type, a `brain.groups[...]` set,
    or your own index array).
  * `run` steps the brain over a sequence of inputs and collects a `Trace`,
    so the whole loop is one call from a notebook.
  * `Readout` fits a linear (ridge) or logistic PCA readout from that activity to
    your own labels, model-selected by cross-validation, and predicts on new
    activity.

Nothing here knows about SSH Fighter, or any other task. `sshfighter/reservoir.py`
is a worked example of using this module for one game; `flyreservoir_example.py`
at the repo root is a minimal one with synthetic data, runnable without any game
or recordings.

Encoders (turning task input into neuron drive) are necessarily task-specific --
you write them by picking `brain.cells([...types], side=...)` and passing
`(idx, amount)` pairs to `brain.step(inject=...)`. `flybrain/eyes.py` is a worked
example of a visual encoder for SSH Fighter.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import BinaryIO

import numpy as np
from scipy.optimize import minimize
from scipy.special import expit
from scipy.stats import rankdata

__all__ = ["Trace", "run", "bases_for", "project", "fit_logistic", "fit_ridge", "auc", "folds", "Readout"]


# ---- trace: turns spikes into features ---------------------------------------------------

class Trace:
    """Exponentially decaying spike trace of a neuron population.

    Pick the population by `types` (a list of MaleCNS cell types, via `brain.cells`),
    `group` (a name from `brain.groups`), or your own `idx` array (neuron indices, or a
    boolean mask over all neurons, as `brain.stimulate` takes). `side` restricts
    `types` to "L" or "R" (see `FlyBrain.cells`).

    With a batched brain (`batch > 1`, several flies stepped together), `aggregate`
    controls what `features()` returns: "mean" (default) is one vector, the flies'
    average trace -- the natural choice when the flies vote on one shared decision;
    "batch" keeps one column per fly, shape (n_neurons, batch), for independent
    per-fly readouts.
    """

    def __init__(self, brain, types: list[str] | None = None, group: str | None = None,
                 idx: np.ndarray | None = None, side: str | None = None, tau: float = 0.1,
                 aggregate: str = "mean"):
        if sum(x is not None for x in (types, group, idx)) != 1:
            raise ValueError("pass exactly one of types, group, idx")
        if idx is None:
            idx = brain.groups[group] if group is not None else brain.cells(types, side=side)
        if aggregate not in ("mean", "batch"):
            raise ValueError('aggregate must be "mean" or "batch"')
        idx = np.asarray(idx)
        if idx.dtype == bool:
            if idx.shape != (brain.n,):
                raise ValueError(f"a boolean idx mask must have one entry per neuron ({brain.n}), got shape {idx.shape}")
            idx = np.flatnonzero(idx)
        self.idx = idx.astype(np.int64).ravel()
        if self.idx.size:
            # Canonicalise negative indices (-1 is the last neuron) before the
            # duplicate handling below: left as-is, [-1, brain.n - 1] looks like
            # two neurons to np.unique, slot[-1] and slot[brain.n - 1] collide,
            # and the -1 entry stays at 0 forever.
            if np.any((self.idx < -brain.n) | (self.idx >= brain.n)):
                raise IndexError(f"neuron indices out of range for a brain with {brain.n} neurons")
            self.idx = np.where(self.idx < 0, self.idx + brain.n, self.idx)
        if self.idx.size == 0:
            asked = f"types={types!r}" if types is not None else f"group={group!r}" if group is not None else "idx"
            raise ValueError(f"empty neuron population: {asked} resolved to no neurons")
        # A neuron may appear more than once (overlapping populations concatenated):
        # keep one trace per unique neuron and expand it back in features(), so every
        # duplicate entry tracks the neuron instead of all but the last staying at 0.
        uniq, self._inv = np.unique(self.idx, return_inverse=True)
        self.slot = np.full(brain.n, -1, np.int64)
        self.slot[uniq] = np.arange(len(uniq))
        self.aggregate = aggregate
        self.batch = brain.batch
        width = len(uniq)
        self.trace = np.zeros(width if aggregate == "mean" else (width, self.batch), np.float32)
        self.decay = np.float32(np.exp(-brain.dt / tau))

    def observe(self, fired) -> np.ndarray:
        """`fired`: whatever `FlyBrain.step()` returned -- one array of spike indices
        (batch 1), or a list of them, one per fly. Returns `features()`."""
        self.trace *= self.decay
        flies = fired if isinstance(fired, list) else [fired]
        if self.aggregate == "mean":
            for f in flies:
                slots = self.slot[f]
                self.trace[slots[slots >= 0]] += 1.0 / len(flies)
        else:
            for b, f in enumerate(flies):
                slots = self.slot[f]
                self.trace[slots[slots >= 0], b] += 1.0
        return self.features()

    def features(self) -> np.ndarray:
        return self.trace[self._inv].copy()

    def reset(self) -> None:
        self.trace[...] = 0


def run(brain, steps: int, encode=None, trace: Trace | None = None, eye_drive=None) -> np.ndarray:
    """Step the brain `steps` times and collect activity, so a whole task can run
    from one call: `activity = flybrain.run(brain, len(inputs), encode=...)`.

    `encode(t)`, if given, returns the `inject` list for step `t` (see
    `FlyBrain.step`) -- typically `encoder.inject(...)` for some task-specific
    encoder built on `brain.cells(...)`. `eye_drive`, if given, is either an
    array (same every step) or `eye_drive(t)`. `trace` defaults to a `Trace`
    over every neuron; pass your own to watch a specific population.

    Returns activity stacked over time: `(steps, n_features)`, or
    `(steps, n_features, batch)` if `trace.aggregate == "batch"`.
    """
    if trace is None:
        trace = Trace(brain, idx=np.arange(brain.n))
    out = []
    for t in range(steps):
        inject = encode(t) if encode is not None else ()
        drive = eye_drive(t) if callable(eye_drive) else eye_drive
        fired = brain.step(eye_drive=drive, inject=inject)
        out.append(trace.observe(fired))
    return np.stack(out)


# ---- PCA basis shared by training and inference ------------------------------------------

def bases_for(X: np.ndarray, ks) -> dict:
    """For each k in `ks`: (mean, projection, scale) of the top-k principal
    components of X's columns. k=None just standardises every column (no PCA)."""
    # averaged in float64: a float32 mean of a steady neuron drifts by ~1e-6, which SVD then takes for a component
    mu = X.mean(0, dtype=np.float64).astype(np.result_type(X.dtype, np.float32))
    out, vt, rank = {}, None, 0
    for k in ks:
        if k is None:
            P = np.eye(X.shape[1], dtype=np.float32)
        else:
            if vt is None:
                _, s, vt = np.linalg.svd(X - mu, full_matrices=False)
                # Centred X has rank at most n - 1 (less if rows repeat): past the
                # rank a "component" is a null direction whose training scale is
                # ~0, so standardising by sd + 1e-6 would blow new data up by ~1e6
                # along it. Keep only the components that exist.
                rank = int((s > s[0] * max(X.shape) * np.finfo(s.dtype).eps).sum()) if s.size and s[0] > 0 else 0
            P = vt[:min(k, rank)].T.astype(np.float32)
        sd = ((X - mu) @ P).std(0)
        if k is None:
            # A steady neuron is the no-PCA form of a null component: its column varies only at
            # float32 rounding level (sd <= 1e-6, the epsilon below), so standardising it would
            # project one new spike to ~1e6 and a weight fitted on the rounding noise would blow
            # the prediction up, exactly as a kept null PC did. Zero those columns instead, so a
            # steady neuron contributes nothing until it actually varied in training.
            steady = sd <= 1e-6
            P[:, steady] = 0
            sd = np.where(steady, 1.0, sd + 1e-6)
        else:
            # Drop principal components whose projected training spread sits at or below the
            # same 1e-6 float32 noise floor (e.g. decayed sub-epsilon traces or float32 traces
            # promoted to float64), so one new spike never divides by ~1e-6 and blows up predictions.
            keep = sd > 1e-6
            P = P[:, keep]
            sd = sd[keep] + 1e-6
        out[k] = (mu, P, sd)
    return out


def project(basis, X: np.ndarray) -> np.ndarray:
    mu, P, sd = basis
    return ((X - mu) @ P) / sd


# ---- fitting: linear (ridge) and logistic readouts ----------------------------------------

def fit_logistic(Z: np.ndarray, y: np.ndarray, lam: float):
    """L2-regularised logistic regression, y in {0, 1}. Returns (weights, bias)."""
    def objective(w):
        z = Z @ w[:-1] + w[-1]
        loss = np.mean(np.logaddexp(0, z) - y * z) + 0.5 * lam * w[:-1] @ w[:-1]
        r = (expit(z) - y) / len(y)
        return loss, np.append(Z.T @ r + lam * w[:-1], r.sum())

    p = float(np.mean(y == 1))
    w0 = np.zeros(Z.shape[1] + 1)
    if 0.0 < p < 1.0:
        w0[-1] = float(np.log(p / (1.0 - p)))
    w = minimize(objective, w0, jac=True, method="L-BFGS-B").x
    return w[:-1], w[-1]


def fit_ridge(Z: np.ndarray, y: np.ndarray, lam: float):
    """Ridge regression. y is (n,) for one output or (n, outputs) for several
    (e.g. one column per class, fit jointly). Returns (weights, bias): weights
    is (features,) or (outputs, features) to match y; bias matches in the same way."""
    single = y.ndim == 1
    y2 = y[:, None] if single else y
    zm, ym = Z.mean(0), y2.mean(0)
    Zc = Z - zm
    W = np.linalg.solve(Zc.T @ Zc + lam * len(y2) * np.eye(Z.shape[1]), Zc.T @ (y2 - ym))
    b = ym - zm @ W
    return (W[:, 0], float(b[0])) if single else (W.T, b)


def auc(y: np.ndarray, s: np.ndarray) -> float:

    """Area under the ROC curve. Tied scores share their average rank; nan if y has only one class."""

    pos, neg = y == 1, y == 0

    if pos.sum() == 0 or neg.sum() == 0:
        return float("nan")

    ranks = rankdata(s)

    return (ranks[pos].sum() - pos.sum() * (pos.sum() + 1) / 2) / (pos.sum() * neg.sum())


def folds(n: int, groups: np.ndarray | None = None, k: int = 5):
    """Cross-validation splits over n samples, as (train_idx, test_idx) pairs.
    With `groups` (one label per sample, e.g. a match or recording id), this is
    leave-one-group-out. Without it, plain k-fold."""
    if groups is not None:
        groups = np.asarray(groups)
        if len(groups) != n:
            raise ValueError(f"groups has {len(groups)} labels for {n} samples")
        for g in np.unique(groups):
            test = np.flatnonzero(groups == g)
            train = np.flatnonzero(groups != g)
            if len(train):
                yield train, test
    else:
        idx = np.arange(n)
        for part in np.array_split(idx, min(k, n)):
            if len(part) == 0 or len(part) == n:
                continue
            test = part
            train = np.setdiff1d(idx, test, assume_unique=True)
            yield train, test


class Readout:
    """A PCA + linear readout: activity -> label, with the PCA rank and L2
    strength picked by cross-validation.

    `kind="ridge"` regresses onto a continuous or multi-column target (mean
    squared error). `kind="logistic"` classifies a binary target in {0, 1}
    (held-out AUC). Both compress activity to its top principal components
    first (see `bases_for`) -- this is what makes it a *reservoir* readout: the
    brain does the nonlinear mixing, the readout only has to be linear on that.
    """

    def __init__(self, kind: str, basis, w, b, cv_score: float, components: int | None, lam: float):
        self.kind, self.basis, self.w, self.b = kind, basis, w, b
        self.cv_score, self.components, self.lam = cv_score, components, lam

    @classmethod
    def fit(cls, X: np.ndarray, y: np.ndarray, kind: str = "ridge", groups: np.ndarray | None = None,
            components=(5, 20, 60), lambdas=(1e-2, 1e-1, 1.0, 10.0), verbose: bool = False) -> "Readout":
        """X: (n_samples, n_features) activity, e.g. from `Trace.features()` stacked
        over time. y: (n_samples,) labels -- 0/1 for `kind="logistic"`, numeric
        (or (n_samples, outputs)) for `kind="ridge"`. `groups`, if given, makes
        cross-validation leave-one-group-out (e.g. one group per recorded episode)
        instead of plain k-fold, so the score isn't inflated by correlated samples
        from the same episode landing in both train and test.

        Every (k, lambda) in the grid is scored by cross-validated held-out AUC
        (logistic) or negative MSE (ridge), averaged over folds; the best is
        refit on all of X, y. One exception: when a held-out fold carries a
        single logistic class -- grouped CV where each episode has one label,
        say its outcome -- that fold's AUC is undefined, so the score instead
        pools every fold's out-of-fold predictions and scores them once.
        (Scoring fold by fold there used to skip every fold, leave all scores
        at -inf, and silently pick the first grid point.)
        """
        if kind not in ("ridge", "logistic"):
            raise ValueError('kind must be "ridge" or "logistic"')
        X = np.asarray(X)
        if X.ndim == 2 and X.shape[0] == 0:
            raise ValueError("X has no samples: cannot fit a readout on zero-row activity")
        if X.ndim == 2 and X.shape[1] == 0:
            raise ValueError("X has no feature columns: cannot fit a readout on zero-width activity")
        fit_fn = fit_logistic if kind == "logistic" else fit_ridge
        grid = [(k, lam) for k in components for lam in lambdas]
        y = np.asarray(y)
        scores = {g: [] for g in grid}
        oof = {g: np.full((len(X),) + y.shape[1:], np.nan) for g in grid}
        pool = False
        for train, test in folds(len(X), groups):
            Xtr, ytr, Xte, yte = X[train], y[train], X[test], y[test]
            pool |= kind == "logistic" and yte.min() == yte.max()
            if kind == "logistic" and ytr.min() == ytr.max():
                # Nothing to learn a boundary from in this fold, but skipping it
                # leaves its rows out of the pooled out-of-fold predictions --
                # and every row of the opposite class sits in this fold, so the
                # pooled rows that remain are single-class and their AUC is NaN
                # for every grid point (grouped CV with a single minority
                # episode always raised "cross-validation produced no score").
                # Score the fold as the null it is: 0.5 in the prior-corrected
                # space the pooled predictions live in, the same value a
                # silent population scores.
                for g in grid:
                    oof[g][test] = 0.5
                    if not pool:
                        score = auc(yte, oof[g][test])
                        if not np.isnan(score):
                            scores[g].append(score)
                continue
            bases = bases_for(Xtr, components)
            prior_logit = 0.0
            if kind == "logistic":
                p_tr = float(np.mean(ytr == 1))
                prior_logit = float(np.log(p_tr / (1.0 - p_tr)))
            for k, lam in grid:
                w, b = fit_fn(project(bases[k], Xtr), ytr, lam)
                pred = project(bases[k], Xte) @ w.T + b if w.ndim > 1 else project(bases[k], Xte) @ w + b
                # Leave-one-group-out shifts each fold's training class ratio in the
                # opposite direction to its held-out label, so pooling raw posteriors
                # ranks strongly regularised folds backwards (AUC -> 0); subtract the
                # training fold's prior log-odds so pooled folds share a 50/50 prior.
                oof[(k, lam)][test] = expit(pred - prior_logit) if kind == "logistic" else pred
                if not pool:
                    score = auc(yte, oof[(k, lam)][test]) if kind == "logistic" else -np.mean((pred - yte) ** 2)
                    if not np.isnan(score):
                        scores[(k, lam)].append(score)
        avg = {}
        for g in grid:
            if pool:
                ok = np.isfinite(oof[g]).reshape(len(X), -1).all(axis=1)
                score = auc(y[ok], oof[g][ok]) if ok.any() else float("nan")
                avg[g] = float(score) if np.isfinite(score) else float("-inf")
            else:
                avg[g] = float(np.mean(scores[g])) if scores[g] else float("-inf")
        k, lam = max(avg, key=avg.get)
        if avg[(k, lam)] == float("-inf"):
            raise ValueError("cross-validation produced no score (too few samples or groups, "
                             "or a single logistic class); cannot pick components/lambda")
        basis = bases_for(X, [k])[k]
        w, b = fit_fn(project(basis, X), y, lam)
        components_used = None if k is None else basis[1].shape[1]
        if verbose:
            print(f"readout: {components_used} components, lambda {lam:g}, "
                  f"cross-validated {'AUC' if kind == 'logistic' else 'neg-MSE'} {avg[(k, lam)]:.3f}")
        return cls(kind, basis, w, b, avg[(k, lam)], components_used, lam)

    def predict(self, x: np.ndarray) -> np.ndarray | float:
        """x: one sample (n_features,) or a batch (n_samples, n_features). Returns
        the raw ridge output, or the logistic probability, in the same shape."""
        single = x.ndim == 1
        z = project(self.basis, x[None] if single else x)
        raw = z @ self.w.T + self.b if self.w.ndim > 1 else z @ self.w + self.b
        out = expit(raw) if self.kind == "logistic" else raw
        return out[0] if single else out

    def save(self, path: str | Path) -> None:
        np.savez(path, kind=self.kind, mu=self.basis[0], P=self.basis[1], sd=self.basis[2],
                 w=self.w, b=np.asarray(self.b), cv_score=self.cv_score,
                 components=self.components if self.components is not None else -1, lam=self.lam)

    @classmethod
    def load(cls, path: str | os.PathLike | BinaryIO) -> "Readout":
        # np.load accepts open files and BytesIO, and save() can write to
        # them, so only do the .npz fallback for real paths — anything else
        # goes straight to np.load.
        if isinstance(path, (str, os.PathLike)):
            path = Path(path)
            if not path.exists() and not path.name.endswith(".npz"):
                # np.savez() appends .npz when saving, so a readout saved to
                # "model" lives at "model.npz" — and one saved to "readout.v2"
                # lives at "readout.v2.npz". Append the suffix instead of
                # replacing it: with_suffix("readout.v2") would look for
                # "readout.npz" and miss the file save() wrote.
                candidate = path.with_name(path.name + ".npz")
                if candidate.exists():
                    path = candidate
        d = np.load(path, allow_pickle=False)
        basis = (d["mu"], d["P"], d["sd"])
        b = d["b"]
        b = float(b) if b.ndim == 0 else b
        components = int(d["components"])
        return cls(str(d["kind"]), basis, d["w"], b, float(d["cv_score"]),
                    None if components < 0 else components, float(d["lam"]))
