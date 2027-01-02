"""Sleep: keep learning from new data without forgetting the old, for any model.

The pattern comes from Google's SLEEP framework (arXiv 2606.03979), which does it for LLM weights. This module does
it for the small models this repo trains (connectome readouts, LightGBM predictors):

    WAKE    sleeper.wake(X, y, context)   the day's examples go to a short-term buffer; nothing is trained
    SLEEP   sleeper.sleep()               offline, once a "night":
      1. consolidate  ADD parameters instead of overwriting: a new head / new trees fitted on tonight's rows plus a
                      rehearsal sample of older rows, with every context (a season, a regime, a task) kept in the
                      sample even when it has not been seen for a while
      2. prune        every `prune_every` nights (or past `max_size`) one fresh fit (init=None) on tonight's
                      training rows plus up to `rehearsal_cap` rehearsal rows instead, so the model doesn't
                      grow forever; a chain seeded with a supplied model skips scheduled prunes
      3. dream        a block bootstrap of the candidate's paired score vs the current model: reshuffled blocks test
                      the candidate, they are never trained on
      4. gate         the candidate is refused when the dream says P(worse on tonight's held-out rows, the newest
                      `val_share` of each context, never trained on) >= `p_worse` (0.8), or when any context's
                      old held-out slice drops by more than `old_tol` (0.01 metric units)
      5. remember     tonight's rows go to long-term memory: a per-context reservoir sample, part of it held out for
                      step 4 forever
    EXPERTS  Sleeper(..., experts=True): one model chain per context, each slept only on its own rows; predict(X,
             context) uses that context's expert (the shared chain when the context has none yet)

    from flybrain.sleep import Sleeper, RidgeHeads
    s = Sleeper(RidgeHeads(lam=1e-2))
    for day in days:
        s.wake(day.X, day.y, context=day.season)
        report = s.sleep()
    y_hat = s.predict(X_new, context="summer")

A Learner is anything with fit(X, y, init=None) -> model (init: the model to EXTEND, old parameters untouched),
predict(model, X) -> array and size(model) -> int. RidgeHeads (numpy) and LightGBMLearner (needs lightgbm) are here.
Worked example: sleep_example.py at the repo root (a connectome fly learning which smells mean food as seasons
change). The Fly Desk's nightly predictor (flytrade/learn/sleep.py) is the same idea on LightGBM.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .reservoir import fit_ridge

__all__ = ["Sleeper", "RidgeHeads", "LightGBMLearner", "Memory", "dream", "r2", "neg_mse"]


# ---- metrics: higher is better ----------------------------------------------------------------

def neg_mse(y: np.ndarray, p: np.ndarray) -> float:
    return -float(np.mean((np.asarray(y, float) - np.asarray(p, float)) ** 2))


def r2(y: np.ndarray, p: np.ndarray) -> float:
    """Variance-weighted R² across outputs, relative to each output's own mean."""
    y, p = np.asarray(y, float), np.asarray(p, float)
    # Pool target variances like the squared errors below. Differences in
    # baseline between outputs are not variation the model needs to explain.
    # A rounded mean can give identical values a tiny nonzero variance.
    # Check equality per output so genuinely small variations still count.
    constant = np.all(y == y[:1], axis=0)
    v = float(np.mean(np.where(constant, 0.0, np.var(y, axis=0))))
    return 1.0 - float(np.mean((y - p) ** 2)) / v if v > 0 else float("nan")


# ---- learners ---------------------------------------------------------------------------------

class RidgeHeads:
    """A linear model that grows by heads. fit(init=None) is one ridge fit; fit(init=model) fits a new head on what
    the model still gets wrong (the residual) and returns model + [head]: the old heads are never changed, so a
    night can only add knowledge on top. The new head is shrunk harder (`grow_lam`) so one night can't swamp the
    rest."""

    def __init__(self, lam: float = 1e-2, grow_lam: float | None = None):
        self.lam = lam
        self.grow_lam = lam * 3 if grow_lam is None else grow_lam

    def fit(self, X, y, init=None):
        X, y = np.asarray(X, float), np.asarray(y, float)
        if init is None:
            return [fit_ridge(X, y, self.lam)]
        r = y - self.predict(init, X)
        return list(init) + [fit_ridge(X, r, self.grow_lam)]

    @staticmethod
    def predict(model, X):
        X = np.asarray(X, float)
        return sum(X @ np.asarray(w).T + b for w, b in model)

    @staticmethod
    def size(model) -> int:
        return len(model)


class LightGBMLearner:
    """LightGBM regression; extending a model adds `grow_rounds` trees with init_model (old trees unchanged)."""

    def __init__(self, params: dict | None = None, rounds: int = 150, grow_rounds: int = 30):
        self.params = {"objective": "huber", "learning_rate": 0.05, "num_leaves": 15, "min_data_in_leaf": 50,
                       "lambda_l2": 10.0, "verbose": -1, "num_threads": 2, "seed": 7, **(params or {})}
        self.rounds, self.grow_rounds = rounds, grow_rounds

    def fit(self, X, y, init=None):
        import lightgbm as lgb
        ds = lgb.Dataset(np.asarray(X, float), np.asarray(y, float))
        return lgb.train(self.params, ds, self.rounds if init is None else self.grow_rounds, init_model=init)

    @staticmethod
    def predict(model, X):
        return model.predict(np.asarray(X, float))

    @staticmethod
    def size(model) -> int:
        return int(model.num_trees())


# ---- long-term memory -------------------------------------------------------------------------

class Memory:
    """Per-context reservoir samples of past rows (at most `cap` each, uniform over everything ever seen in that
    context), plus a held-out share per context that is only ever used to check for forgetting."""

    def __init__(self, cap: int = 20_000, hold_out: float = 0.1, seed: int = 0):
        self.cap, self.hold_out = cap, hold_out
        self.rng = np.random.default_rng(seed)
        self.train: dict = {}      # context -> [X, y, seen]
        self.held: dict = {}

    def _add(self, store: dict, ctx, X, y) -> None:
        if ctx not in store:
            store[ctx] = [X[:0].copy(), y[:0].copy(), 0]
        mX, my, seen = store[ctx]
        # Reservoir sampling (Algorithm R). Rows that still fit are appended in
        # one concatenate: appending row by row recopies the whole reservoir
        # every row, so filling a cap-sized memory costs O(cap^2) row copies.
        # The replacement draws below stay one per remaining row, in order, so
        # a given seed keeps exactly the reservoir the per-row loop kept.
        take = max(0, min(self.cap - len(mX), len(X)))
        if take:
            mX, my = np.concatenate([mX, X[:take]]), np.concatenate([my, y[:take]])
            seen += take
        for i in range(take, len(X)):
            seen += 1
            j = int(self.rng.integers(0, seen))
            if j < self.cap:
                mX[j], my[j] = X[i], y[i]
        store[ctx] = [mX, my, seen]

    def add(self, X, y, contexts, *, held: np.ndarray | None = None) -> None:
        """contexts: one label per row, or one label for all rows (as in Sleeper.wake)."""
        X, y = np.asarray(X, float), np.asarray(y, float)
        # A single label for the whole batch must not be read as an iterable of
        # labels: np.asarray("summer", dtype=object) is 0-d, iterating it yields
        # its characters, no row matches any of them, and every row was silently
        # dropped -- the memory stayed empty and rehearsal/gate saw no past.
        contexts = np.asarray([contexts] * len(X) if np.ndim(contexts) == 0 else contexts, dtype=object)
        held = (self.rng.random(len(X)) < self.hold_out) if held is None else np.asarray(held, dtype=bool)
        for ctx in dict.fromkeys(contexts.tolist()):
            m = contexts == ctx
            if (m & held).any():
                self._add(self.held, ctx, X[m & held], y[m & held])
            if (m & ~held).any():
                self._add(self.train, ctx, X[m & ~held], y[m & ~held])

    def sample(self, n: int, only=None) -> tuple[np.ndarray, np.ndarray]:
        """n rows split EVENLY over the contexts (as far as each has rows): a context seen long ago gets the same
        share as yesterday's."""
        ctxs = [c for c in self.train if (only is None or c == only) and len(self.train[c][0])]
        if not ctxs or n <= 0:
            return None, None
        # Water-fill an even share, capped by what each context has; the rows
        # that do not divide evenly (including a sample smaller than the
        # number of contexts) go to contexts drawn at random. Handing them
        # out in insertion order instead left the oldest contexts -- the ones
        # not seen for a while -- out of every small rehearsal sample, and
        # gave the remainder row to the newest context every night.
        per = {c: 0 for c in ctxs}
        left, active = n, list(ctxs)
        while left > 0 and active:
            share, _ = divmod(left, len(active))
            if share == 0:
                for i in self.rng.permutation(len(active))[:left]:
                    per[active[i]] += 1
                break
            still = []
            for c in active:
                give = min(share, len(self.train[c][0]) - per[c])
                per[c] += give
                left -= give
                if per[c] < len(self.train[c][0]):
                    still.append(c)
            active = still
        Xs, ys = [], []
        for c, k in per.items():
            mX, my, _ = self.train[c]
            idx = self.rng.choice(len(mX), k, replace=False)
            Xs.append(mX[idx])
            ys.append(my[idx])
        return np.concatenate(Xs), np.concatenate(ys)

    def old(self, only=None) -> tuple[np.ndarray, np.ndarray]:
        parts = [v for c, v in self.held.items() if (only is None or c == only) and len(v[0])]
        if not parts:
            return None, None
        return np.concatenate([p[0] for p in parts]), np.concatenate([p[1] for p in parts])

    def rows(self, only=None) -> int:
        return sum(len(v[0]) for c, v in self.train.items() if only is None or c == only)


# ---- dream ------------------------------------------------------------------------------------

def dream(diff, n: int = 2000, seed: int = 0) -> dict:
    """Bootstrap of a per-block paired difference (candidate minus current): P(the candidate is worse) and a 90%
    interval. The reshuffled blocks are the 'dreams': a test, never training data."""
    x = np.asarray(diff, float)
    x = x[np.isfinite(x)]
    if len(x) < 3:
        return {"blocks": int(len(x)), "mean": float(x.mean()) if len(x) else None, "p_worse": None}
    rng = np.random.default_rng(seed)
    means = x[rng.integers(0, len(x), (n, len(x)))].mean(axis=1)
    return {"blocks": int(len(x)), "mean": float(x.mean()), "p_worse": float((means < 0).mean()),
            "lo": float(np.percentile(means, 5)), "hi": float(np.percentile(means, 95))}


def _blocks(metric, y, a, b, k: int) -> np.ndarray:
    cuts = np.array_split(np.arange(len(y)), max(1, min(k, len(y) // 5)))
    return np.array([metric(y[c], a[c]) - metric(y[c], b[c]) for c in cuts if len(c)])


# ---- the sleeper ------------------------------------------------------------------------------

@dataclass
class Sleeper:
    learner: object
    model: object = None
    metric: object = neg_mse
    experts: bool = False
    prune_every: int = 7
    max_size: int | None = None
    rehearsal_ratio: float = 3.0
    rehearsal_cap: int = 50_000
    val_share: float = 0.25
    old_tol: float = 0.01          # how much worse on the old slice a candidate may be (in metric units)
    p_worse: float = 0.8           # refuse when the dream says P(worse on tonight's rows) >= this
    memory_cap: int = 20_000
    hold_out: float = 0.1
    blocks: int = 10
    seed: int = 0
    nights: int = 0
    chains: dict = field(default_factory=dict)
    history: list = field(default_factory=list)

    def __post_init__(self):
        self.memory = Memory(self.memory_cap, self.hold_out, self.seed)
        self._buf: list = []
        # A supplied model knows things memory has never seen: no rehearsal row and no old slice covers
        # them, so a prune (a fresh fit on memory alone) loses them and the gate cannot notice. The
        # chains that carry that knowledge skip the scheduled prunes; max_size still prunes them.
        self._seeded: set = set()
        self._chain_nights: dict = {}
        if self.model is not None:
            self.chains["all"] = self.model
            self._seeded.add("all")

    # -- wake
    def wake(self, X, y, context="all") -> None:
        """Keep the day's examples for tonight. context: one label for all rows, or one per row."""
        X, y = np.asarray(X, float), np.asarray(y, float)
        if len(X) != len(y):
            raise ValueError(f"X and y must have the same length, got {len(X)} and {len(y)}")
        ctx = np.asarray([context] * len(X) if np.ndim(context) == 0 else context, dtype=object)
        if len(ctx) != len(X):
            raise ValueError(f"context has {len(ctx)} labels for {len(X)} rows")
        if len(X) == 0:
            return
        self._buf.append((X, y, ctx))

    # -- use
    def predict(self, X, context=None):
        X = np.asarray(X, float)
        if "all" not in self.chains:
            # No model exists yet: sleep at least once before predicting,
            # instead of a bare KeyError('all') from the chain lookup.
            raise RuntimeError("no model yet: sleep at least once before predicting")
        if X.ndim == 1 and len(X):
            # A single sample (e.g. Trace.features()) must be reshaped on every
            # path, not only expert+context: learners such as LightGBM require
            # 2-D input, so predict(x) and non-expert predict(x, context=...)
            # otherwise hand the learner a 1-D array.
            if self.experts and context is not None:
                # context may be one label or one label per row (as on the
                # 2-D path below); a single sample takes a one-label row
                # list too, instead of silently falling back to the shared
                # chain and ignoring the expert it names.
                if np.ndim(context) == 0:
                    label = context
                else:
                    labels = np.asarray(context, dtype=object)
                    if labels.shape != (1,):
                        raise ValueError(f"context has {labels.size} labels for one sample")
                    label = labels[0]
                chain = self.chains.get(("expert", label), self.chains["all"])
            else:
                chain = self.chains["all"]
            return self.learner.predict(chain, X[None])[0]
        if not self.experts or context is None or len(X) == 0:
            return self.learner.predict(self.chains["all"], X)
        ctx = np.asarray([context] * len(X) if np.ndim(context) == 0 else context, dtype=object)
        out = None
        for c in dict.fromkeys(ctx.tolist()):
            m = ctx == c
            pred = np.asarray(self.learner.predict(self.chains.get(("expert", c), self.chains["all"]), X[m]))
            if out is None:
                out = np.empty((len(X), *pred.shape[1:]), dtype=pred.dtype)
            out[m] = pred
        return out

    # -- sleep
    def sleep(self) -> dict:
        if not self._buf:
            return {"night": self.nights, "skipped": "nothing learned today"}
        X = np.concatenate([b[0] for b in self._buf])
        y = np.concatenate([b[1] for b in self._buf])
        ctx = np.concatenate([b[2] for b in self._buf])
        if len(X) == 0:
            # a day with no examples is nothing learned, like no day at all:
            # fitting on zero rows used to die in fit_ridge (singular matrix)
            self._buf = []
            return {"night": self.nights, "skipped": "nothing learned today"}
        self.nights += 1
        report = {"night": self.nights, "rows": int(len(X)), "chains": {}}
        # A context that first appears tonight starts from the shared model as of
        # last night, not the one the shared chain is about to become: tonight's
        # shared head is trained on tonight's rows, so starting there would fit
        # the new expert's train rows twice and could put its held-out rows in
        # the shared training slice, leaving the gate nothing held out to check.
        shared = self.chains.get("all")
        # Draw the long-term forgetting slice before fitting tonight's chains so
        # rows stored in memory.held are genuinely never trained on: drawing it
        # in memory.add() afterwards put in-sample training rows into memory.held,
        # inflating the current model's score past the noise floor and making
        # later consolidations and prunes fail the forgetting gate on stationary data.
        held = self.memory.rng.random(len(X)) < self.memory.hold_out
        report["chains"]["all"] = self._sleep_chain("all", X, y, None, ctx=ctx, held=held,
                                                    held_pos=np.arange(len(X)))
        if self.experts:
            for c in dict.fromkeys(ctx.tolist()):
                m = ctx == c
                # Keep report["chains"]["all"] for the shared chain when a batch
                # uses wake()'s default context="all".
                rep_key = ("expert", c) if c == "all" else c
                report["chains"][rep_key] = self._sleep_chain(("expert", c), X[m], y[m], c, shared, ctx=ctx[m],
                                                              held=held, held_pos=np.flatnonzero(m))
        self.memory.add(X, y, ctx, held=held)
        self._buf = []
        self.model = self.chains.get("all")
        self.history.append(report)
        return report

    def _sleep_chain(self, key, X, y, only, shared=None, ctx=None, held=None, held_pos=None) -> dict:
        rng = np.random.default_rng(self.seed + self.nights)
        cur = self.chains.get(key)
        if cur is None and key != "all":
            cur = shared                                 # a new expert starts from last night's shared model
        # int() truncation would give a small night (3 rows at val_share
        # 0.25) no held-out rows at all: the candidate then trains on every
        # row and the tonight gate below never runs. Hold out at least one
        # row whenever a train row remains.
        # Hold out the newest rows of EACH context, not just the newest rows overall:
        # wake() is usually called once per context, so the newest rows overall are
        # only the last context woken, and the gate would never see tonight's other
        # contexts -- a candidate could regress on them and still be accepted.
        val = np.zeros(len(X), bool)
        groups = [np.arange(len(X))] if ctx is None else [np.flatnonzero(ctx == c) for c in dict.fromkeys(ctx.tolist())]
        if cur is not None and len(X) >= 2:
            if len(groups) == 1:
                val[len(X) - min(len(X) - 1, max(1, int(len(X) * self.val_share))):] = True
            else:
                for idx in groups:
                    if len(idx) >= 2:
                        val[idx[len(idx) - min(len(idx) - 1, max(1, int(len(idx) * self.val_share))):]] = True
                    else:
                        # A singleton context's only row is held out too, when
                        # other contexts provide training rows: exempting it
                        # trained on it and never gated it, and a night of
                        # nothing but singletons skipped tonight's gate
                        # entirely even with a current model to check against.
                        val[idx] = True
                if val.all():
                    val[groups[0][0]] = False   # all singletons: keep one train row, gate the rest
        n_val = int(val.sum())
        train = ~val
        if held is not None:
            for idx in groups:
                g_train = idx[train[idx]]
                if g_train.size and held[held_pos[g_train]].all():
                    # Every training row of this context was drawn into the
                    # forgetting slice (e.g. a small/new context woken beside a
                    # larger one, or a one-row night): keep it for training and
                    # unmark it in the shared draw so memory.add stores it as
                    # train rows; tonight's val rows stay held.
                    held[held_pos[g_train]] = False
            train = train & ~held[held_pos]
        Xt, yt, Xv, yv = X[train], y[train], X[val], y[val]
        # Pruning shrinks a chain that exists. A context first seen tonight has
        # no chain yet: `cur` is only the shared model it starts from, so a
        # prune night (or the shared model reaching max_size) must not make
        # its first expert a fresh fit on tonight's rows alone, discarding
        # everything the shared model knows that tonight does not show.
        chain_night = self._chain_nights.get(key, 0) + 1
        self._chain_nights[key] = chain_night
        if key not in self.chains and shared is not None and "all" in self._seeded:
            self._seeded.add(key)                        # a new expert starts from the supplied knowledge too
        # Count nights per chain so an expert seen on a periodic schedule (e.g.
        # alternating contexts at prune_every=2, or day-of-week contexts at the
        # default prune_every=7) still prunes every prune_every nights it sleeps
        # instead of missing self.nights % prune_every == 0 forever.
        prune = key in self.chains and cur is not None and ((chain_night % self.prune_every == 0 and key not in self._seeded) or
                                     (self.max_size is not None and self.learner.size(cur) >= self.max_size))
        n_reh = (self.rehearsal_cap if prune else min(self.rehearsal_cap, int(len(Xt) * self.rehearsal_ratio)))
        rX, ry = self.memory.sample(n_reh, only)
        if rX is not None:
            Xt, yt = np.concatenate([rX, Xt]), np.concatenate([ry, yt])
        order = rng.permutation(len(Xt))
        Xt, yt = Xt[order], yt[order]
        if cur is None:
            self.chains[key] = self.learner.fit(Xt, yt)
            return {"mode": "first", "accepted": True, "size": self.learner.size(self.chains[key])}
        cand = self.learner.fit(Xt, yt, init=None if prune else cur)
        out = {"mode": "prune" if prune else "consolidate", "rehearsal": int(0 if rX is None else len(rX))}
        why = []
        if n_val:
            candidate_pred = self.learner.predict(cand, Xv)
            current_pred = self.learner.predict(cur, Xv)
            diffs = _blocks(self.metric, yv, candidate_pred, current_pred, self.blocks)
            d = dream(diffs, seed=self.seed + self.nights)
            out["recent"] = d
            # dream drops non-finite blocks, and even the MSE fallback can be NaN.
            if not np.isfinite(candidate_pred).all():
                why.append("non-finite predictions on tonight's held-out rows")
            elif d["p_worse"] is None:
                mc, mo = self.metric(yv, candidate_pred), self.metric(yv, current_pred)
                if not (np.isfinite(mc) and np.isfinite(mo)):
                    mc, mo = neg_mse(yv, candidate_pred), neg_mse(yv, current_pred)
                if mc < mo:
                    why.append("worse on tonight's held-out rows")
            elif d["p_worse"] >= self.p_worse:
                why.append(f"worse on tonight's held-out rows (p {d['p_worse']:.2f})")
            if not why and not np.all(np.isfinite(diffs)):
                # dream() drops non-finite block differences, e.g. r2 on a
                # constant-target block. With enough varying blocks left the
                # bootstrap still runs, so a candidate that is catastrophic
                # on the constant blocks (and worse on tonight's rows
                # overall) passed on the varying blocks alone. The metric
                # is undefined on part of the slice, so -- like the
                # constant-slice fallbacks above and on the old slice --
                # also require the candidate to be no worse in neg_mse
                # over the whole held-out slice.
                if neg_mse(yv, candidate_pred) < neg_mse(yv, current_pred):
                    why.append("worse on tonight's held-out rows")
        # forgetting is checked per context: a gain on one never pays for a loss on another
        out["old"] = {}
        for c in ([only] if only is not None else list(self.memory.held)):
            oX, oy = self.memory.old(c)
            if oX is None:
                continue
            cand_old = self.learner.predict(cand, oX)
            cur_old = self.learner.predict(cur, oX)
            sc, so = self.metric(oy, cand_old), self.metric(oy, cur_old)
            if not (np.isfinite(sc) and np.isfinite(so)):
                sc, so = neg_mse(oy, cand_old), neg_mse(oy, cur_old)
            out["old"][str(c)] = {"candidate": sc, "current": so}
            if not np.isfinite(cand_old).all():
                why.append(f"non-finite predictions on the old slice for {c}")
            elif sc < so - self.old_tol:
                why.append(f"forgets {c}: old slice {sc:.4f} < {so:.4f} - {self.old_tol}")
        out["accepted"], out["why"] = not why, why
        if not why:
            self.chains[key] = cand
            if prune:
                self._seeded.discard(key)                # fitted on memory alone now: nothing supplied left to protect
        elif key not in self.chains:                     # a refused first night for an expert: it starts as the shared one
            # The shared chain as it now stands, not `cur` (last night's): the
            # candidate was built from last night's so its gate stayed held out,
            # but pinning the refused expert there would throw away tonight's
            # accepted shared update and leave this context predicting worse
            # than one that has never been seen (which falls back to shared).
            self.chains[key] = self.chains.get("all", cur)
        out["size"] = self.learner.size(self.chains[key])
        return out
