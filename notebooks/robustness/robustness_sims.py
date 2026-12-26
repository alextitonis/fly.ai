"""Simulation protocols and statistics for notebooks/robustness.ipynb (issue #205).

Every protocol is a minimal copy of the source notebook's own code on main. Each function names the
cell it comes from. What changed: tonic and gain are set on the brain instance for one grid point and
put back afterwards (`at_point`), and each run also records the whole-brain spike count per step of
the blank, for the settled rule. Nothing in `flybrain/` is changed.

The notebook runs these functions in worker processes (one numba thread each), so everything a
worker needs comes in through `init_worker(spec)`.
"""
from __future__ import annotations

import copy
import time

import numpy as np
from scipy import stats

DEFAULTS = dict(tonic=0.14, gain=3.0, noise_hz=1.2, noise_amp=0.22)
MULTS = (0.8, 0.9, 1.0, 1.1, 1.2)
SETTLED_TOL = (0.25, 0.20)          # |last third - first third| <= max(0.25 Hz, 20% of the mean) (#103)

_SPEC: dict | None = None
_BRAINS: dict = {}


# ---------------------------------------------------------------------------------------------
# parameters: set on the instance for one grid point, restored and checked afterwards
# ---------------------------------------------------------------------------------------------
def is_default(b) -> bool:
    """heading_bump.ipynb cell 3 (`is_default`)."""
    return all(np.isclose(getattr(b, k), v) for k, v in DEFAULTS.items())


def class_untouched() -> bool:
    from flybrain import FlyBrain
    return (FlyBrain.tonic, FlyBrain.gain, FlyBrain.noise_hz, FlyBrain.noise_amp) == (0.14, 3.0, 1.2, 0.22)


class at_point:
    """tonic and gain at multiples of this instance's defaults, inside a `with` block only.

    Like `set_params` in resting_regimes.ipynb cell 3: the instance attributes are set, the class is
    never touched. On exit the instance's own values are put back and both are asserted."""

    def __init__(self, b, m_tonic: float, m_gain: float):
        self.b, self.mt, self.mg = b, float(m_tonic), float(m_gain)

    def __enter__(self):
        assert is_default(self.b) and class_untouched(), "brain not at defaults before a grid point"
        self.saved = (self.b.tonic, self.b.gain, self.b.noise_hz, self.b.noise_amp)
        self.b.tonic = self.saved[0] * self.mt
        self.b.gain = self.saved[1] * self.mg
        return self.b

    def __exit__(self, *exc):
        self.b.tonic, self.b.gain, self.b.noise_hz, self.b.noise_amp = self.saved
        assert is_default(self.b) and class_untouched(), "defaults not restored after a grid point"


def settled(first, last, mean, tol=SETTLED_TOL):
    """heading_bump.ipynb cell 12 (`settled`), the #103 rule."""
    if any(np.ndim(v) != 0 or not np.isfinite(v) for v in (first,last,mean)) or mean < 0 or len(tol) != 2 or any(not np.isfinite(t) or t < 0 for t in tol):
        raise ValueError(f"settled needs finite scalar rates, mean >= 0 and non-negative tol, not {first!r}, {last!r}, {mean!r}, {tol!r}")
    return np.abs(np.asarray(last) - np.asarray(first)) <= np.maximum(tol[0], tol[1] * np.asarray(mean))


def _thirds(tot_per_step, n, dt):
    """Whole-brain rate (Hz per neuron) over the first third, last third and all of a blank window."""
    _t = np.asarray(tot_per_step, float)
    if _t.ndim != 1 or len(_t) < 3 or not np.isfinite(_t).all() or (_t < 0).any() or isinstance(n,bool) or not isinstance(n,(int,np.integer)) or n < 1 or isinstance(dt,bool) or not np.isfinite(dt) or dt <= 0:
        raise ValueError(f"_thirds needs >= 3 finite non-negative counts, n >= 1 and dt > 0, not shape {_t.shape}, n {n!r}, dt {dt!r}")
    tot_per_step = _t
    t = np.asarray(tot_per_step, float)
    k = len(t) // 3
    f, l_, m = t[:k].mean() / (n * dt), t[-k:].mean() / (n * dt), t.mean() / (n * dt)
    return dict(blank_hz_first=f, blank_hz_last=l_, blank_hz=m, settled=bool(settled(f, l_, m)))


# ---------------------------------------------------------------------------------------------
# workers
# ---------------------------------------------------------------------------------------------
def init_worker(spec: dict) -> None:
    global _SPEC
    _SPEC = spec


def _brain(sensory_input: bool, batch: int):
    from flybrain import FlyBrain
    key = (sensory_input, batch)
    if key not in _BRAINS:
        b = FlyBrain(device="cpu", seed=0, batch=batch, sensory_input=sensory_input)
        assert is_default(b) and np.isclose(b.dt, _SPEC["dt"])
        _BRAINS[key] = b
    return _BRAINS[key]


def run_task(task):
    """task = (result, m_tonic, m_gain). Returns per-unit rows (seed or fly) and the wall time."""
    name, mt, mg = task
    t0 = time.time()
    rows = {"sugar": sugar, "grooming": grooming, "escape": escape, "apl": apl, "bump": bump}[name](mt, mg)
    for r in rows:
        r.update(result=name, m_tonic=mt, m_gain=mg)
    import numba
    return dict(result=name, m_tonic=mt, m_gain=mg, seconds=time.time() - t0, rows=rows,
                numba_threads=numba.get_num_threads())


# ---------------------------------------------------------------------------------------------
# 1. sugar -> MN9, sugar_feeding.ipynb (cells 5, 7, 19): sensory_input=False, 50 Hz, 20 seeds
# ---------------------------------------------------------------------------------------------
def _sugar_trial(b, cells, rate, seed, mn9_r, kick, warm_s, win_s):
    """sugar_feeding.ipynb cell 7 (`trial`), contralateral (right) MN9 only, plus the whole-brain count."""
    b.reset(seed)
    rng = np.random.default_rng([41, seed])
    warm, win = round(warm_s / b.dt), round(win_s / b.dt)
    p = rate * b.dt
    mn, tot = 0, []
    for t in range(warm + win):
        inject = ()
        if t >= warm and len(cells):
            u = rng.random(len(cells))
            if p > 0:
                inject = [(cells[u < p], kick)]
        fired = b.step(inject=inject)
        if t >= warm:
            mn += int(np.isin(mn9_r, fired).sum())
            tot.append(len(fired))
    return mn, tot


def sugar(mt, mg):
    S = _SPEC["sugar"]
    b = _brain(False, 1)
    rows = []
    with at_point(b, mt, mg):
        for seed in S["seeds"]:
            base, tot = _sugar_trial(b, np.array([], np.int64), 0, seed, S["mn9_R"], S["kick"], S["warm_s"], S["win_s"])
            stim, _ = _sugar_trial(b, S["cells"], S["rate"], seed, S["mn9_R"], S["kick"], S["warm_s"], S["win_s"])
            rows.append(dict(unit=seed, seed=seed, blank=base, stim=stim, effect=stim - base,
                             **_thirds(tot, b.n, b.dt)))
    return rows


# ---------------------------------------------------------------------------------------------
# 2. JO-CE -> aBN1, antennal_grooming.ipynb (cells 1, 3, 5, 9, 11): strength 1.0, 2 x 16 flies
# ---------------------------------------------------------------------------------------------
def _batch_trial(b, target, amount, seed, warm, steps, read):
    """antennal_grooming.ipynb cell 9 / escape_response.ipynb cell 5 (`trial`): reset, `warm` silent
    steps, then `steps` with `amount` injected into `target` every step. Returns the spike count of
    each `read` cell per fly, the step of its first spike per fly (-1 = none) and the whole-brain
    count per step per fly."""
    b.reset(seed)
    for _ in range(warm):
        b.step()
    B = b.batch
    counts = np.zeros((len(read), B), np.int32)
    first = np.full((len(read), B), -1)
    tot = np.zeros((steps, B), np.int64)
    inject = [(target, amount)] if (target is not None and amount > 0) else []
    for s in range(steps):
        for k, f in enumerate(b.step(inject=inject)):
            hit = np.isin(read, f)
            counts[hit, k] += 1
            first[hit & (first[:, k] < 0), k] = s
            tot[s, k] = len(f)
    return counts, first, tot


def grooming(mt, mg):
    A = _SPEC["grooming"]
    b = _brain(True, A["batch"])
    read = np.array([A["abn1_L"], A["abn1_R"]])
    win = A["steps"] * b.dt
    rows = []
    with at_point(b, mt, mg):
        for seed in A["seeds"]:
            cb, _, tot = _batch_trial(b, None, 0.0, seed, A["warm"], A["steps"], read)
            cs, _, _ = _batch_trial(b, A["jo_ce_L"], A["strength"], seed, A["warm"], A["steps"], read)
            for k in range(b.batch):
                rows.append(dict(unit=seed * b.batch + k, seed=seed, fly=k,
                                 blank=cb[0, k] / win, stim=cs[0, k] / win, effect=(cs[0, k] - cb[0, k]) / win,
                                 effect_count=int(cs[0, k] - cb[0, k]),
                                 abn1_R_effect=(cs[1, k] - cb[1, k]) / win, **_thirds(tot[:, k], b.n, b.dt)))
    return rows


# ---------------------------------------------------------------------------------------------
# 3. LC4/LPLC2 -> DNp01, escape_response.ipynb (cells 1, 3, 5, 17): left both types, 0.1 V, 2 x 16 flies
# ---------------------------------------------------------------------------------------------
def escape(mt, mg):
    E = _SPEC["escape"]
    b = _brain(True, E["batch"])
    read = np.array([E["gf_L"], E["gf_R"]])
    win = E["steps"] * b.dt
    rows = []
    with at_point(b, mt, mg):
        for seed in E["seeds"]:
            cb, fb, tot = _batch_trial(b, None, 0.0, seed, E["warm"], E["steps"], read)
            cs, fs, _ = _batch_trial(b, E["target"], E["strength"], seed, E["warm"], E["steps"], read)
            for k in range(b.batch):
                rows.append(dict(unit=seed * b.batch + k, seed=seed, fly=k,
                                 blank=cb[0, k] / win, stim=cs[0, k] / win, effect=(cs[0, k] - cb[0, k]) / win,
                                 effect_count=int(cs[0, k] - cb[0, k]),
                                 fired_blank=bool(fb[0, k] >= 0), fired_stim=bool(fs[0, k] >= 0),
                                 gf_R_effect=(cs[1, k] - cb[1, k]) / win, **_thirds(tot[:, k], b.n, b.dt)))
    return rows


# ---------------------------------------------------------------------------------------------
# 4. APL sparseness, apl_sparseness.ipynb (cells 1, 5, 7, 9, 13, 17): APL x16, odors 1.0 V vs null
# ---------------------------------------------------------------------------------------------
def _apl_run(b, seed, idx, amount, is_kc, n_kc, T, on, tail):
    """apl_sparseness.ipynb cell 5 (`run`), plus the whole-brain count per step in the window."""
    b.reset(seed)
    counts = np.zeros(b.n, np.int32)
    kc_step, tot = [], []
    for t in range(T):
        fired = b.step(inject=[(idx, amount)] if (on[0] <= t < on[1] and len(idx)) else ())
        if on[0] <= t < on[1] + tail:
            counts[fired] += 1
            kc_step.append(is_kc[fired].sum() / n_kc)
            tot.append(len(fired))
    return counts, float(np.mean(kc_step)), tot


def apl(mt, mg):
    P = _SPEC["apl"]
    b = _brain(False, 1)
    kc = P["kc"]
    is_kc = np.zeros(b.n, bool)
    is_kc[kc] = True
    orig = b.weights
    w = orig.copy()                       # apl_sparseness.ipynb cell 7 (`scaled`): APL's output columns x gain
    for c in P["apl"]:
        w[b.indptr[c]:b.indptr[c + 1]] *= P["apl_gain"]
    b.weights = w
    rows = []
    try:
        with at_point(b, mt, mg):
            for seed in P["seeds"]:
                run = lambda idx, a: _apl_run(b, seed, idx, a, is_kc, len(kc), P["T"], P["on"], P["tail"])
                blank_c, blank_f, tot = run(np.empty(0, np.int64), 0.0)
                resp = []
                for name, idx in P["odors"].items():
                    c, _, _ = run(idx, P["strength"])
                    resp.append(float(((c[kc].astype(int) - blank_c[kc]) >= P["resp"]).mean()))
                c, _, _ = run(P["null"], P["strength"])
                null = float(((c[kc].astype(int) - blank_c[kc]) >= P["resp"]).mean())
                rows.append(dict(unit=seed, seed=seed, rest_kc_per_step=blank_f, responding=float(np.mean(resp)),
                                 null_responding=null, effect=float(np.mean(resp)) - null,
                                 **_thirds(tot, b.n, b.dt)))
    finally:
        b.weights = orig
    assert b.weights is orig
    return rows


# ---------------------------------------------------------------------------------------------
# 5. E-PG bump, heading_bump.ipynb (cells 3, 5, 12, 15, 24): one wedge's E-PGs at 1.0 V, all 8 wedges
# ---------------------------------------------------------------------------------------------
def snapshot(br):
    """heading_bump.ipynb cell 15."""
    return dict(v=br.v.copy(), fired=br.fired.copy(), steps=br.steps, rng=copy.deepcopy(br.rng))


def restore(br, s):
    """heading_bump.ipynb cell 15."""
    assert br.last_spike is None
    br.v, br.fired, br.steps, br.rng = s["v"].copy(), s["fired"].copy(), s["steps"], copy.deepcopy(s["rng"])


def pva(r, theta):
    """heading_bump.ipynb cell 24 (`pva`), one fly: r is (bins, 8)."""
    r = np.asarray(r, float); theta = np.asarray(theta, float)
    if r.ndim != 2 or not r.size or r.shape[1] != len(theta) or theta.ndim != 1 or not np.isfinite(r).all() or (r < 0).any() or not np.isfinite(theta).all():
        raise ValueError(f"pva needs finite non-negative (bins, wedges) counts and matching finite theta, not shapes {r.shape}, {theta.shape}")
    tot = r.sum(1)
    z = (r * np.exp(1j * theta)[None, :]).sum(1)
    with np.errstate(invalid="ignore", divide="ignore"):
        L = np.where(tot > 0, np.abs(z) / tot, 0.0)
    ang = np.where(tot > 0, np.angle(z), np.nan)
    return L, ang


def wrap_deg(x):
    if np.ndim(x) != 0 and not isinstance(x,(list,tuple,np.ndarray)) or not np.isfinite(np.asarray(x,float)).all() or isinstance(x,bool):
        raise ValueError(f"wrap_deg needs finite degrees, not {x!r}")
    return (np.asarray(x) + 180) % 360 - 180


def _bump_run(b, wedge_code, stim, H, T):
    """heading_bump.ipynb cell 15 (`run`), counting E-PG spikes per wedge and the whole brain per step and fly."""
    B = b.batch
    cnt = np.zeros((T, 8, B), np.int32)
    tot = np.zeros((T, B), np.int64)
    for s in range(T):
        inj = [(stim, H["level"])] if (stim is not None and H["on"] <= s < H["off"]) else []
        for k, f in enumerate(b.step(inject=inj)):
            cnt[s, :, k] = np.bincount(wedge_code[f], minlength=9)[:8]
            tot[s, k] = len(f)
    return cnt, tot


def bump(mt, mg):
    """heading_bump.ipynb cells 22 and 24: per fly, then the mean of a seed's flies. The blank runs the full
    5 s (rule 1, settled, is applied to it as published); the stimulus runs stop at t_run steps."""
    H = _SPEC["bump"]
    b = _brain(True, H["batch"])
    n_w = np.array([len(x) for x in H["epg_w"]])
    theta = np.arange(8) * 2 * np.pi / 8
    BIN, dt = H["bin"], b.dt
    nb = H["t_run"] // BIN
    bf = H["off"] // BIN
    i05 = bf + int(round(0.5 / (BIN * dt)))
    assert i05 < nb

    def rates(cnt):                                  # (T, 8) of one fly -> (bins, 8) Hz per cell
        return cnt[:nb * BIN].reshape(nb, BIN, 8).sum(1) / n_w[None, :] / (BIN * dt)

    rows = []
    with at_point(b, mt, mg):
        for seed in H["seeds"]:
            b.reset(seed)
            for _ in range(H["settle"]):
                b.step()
            snap = snapshot(b)
            cb, tot = _bump_run(b, H["wedge_code"], None, H, H["t_blank"])
            runs = []
            for w in range(8):
                restore(b, snap)
                runs.append(_bump_run(b, H["wedge_code"], H["epg_w"][w], H, H["t_run"])[0])
            flies = []
            for k in range(b.batch):
                Lb, _ = pva(rates(cb[:, :, k]), theta)
                L_end, err, L05 = [], [], []
                for w in range(8):
                    L, A = pva(rates(runs[w][:, :, k]), theta)
                    L_end.append(L[bf - 1] - Lb[bf - 1])
                    if np.isfinite(A[bf - 1]):
                        err.append(abs(wrap_deg(np.degrees(A[bf - 1]) - w * 45)))
                    L05.append(L[i05] - Lb[i05])
                th = _thirds(tot[:, k], b.n, dt)
                ep = _thirds(cb[:, :, k].sum(1), n_w.sum(), dt)
                flies.append(dict(L_end=np.mean(L_end), err=np.mean(err) if err else np.nan, L05=np.mean(L05),
                                  bf=th["blank_hz_first"], bl=th["blank_hz_last"], bm=th["blank_hz"],
                                  ef=ep["blank_hz_first"], el=ep["blank_hz_last"], em=ep["blank_hz"]))
            f = {k: float(np.nanmean([x[k] for x in flies])) for k in flies[0]}
            ok_b, ok_e = bool(settled(f["bf"], f["bl"], f["bm"])), bool(settled(f["ef"], f["el"], f["em"]))
            rows.append(dict(unit=seed, seed=seed, effect=f["L_end"], angle_err_deg=f["err"], L_05=f["L05"],
                             blank_hz_first=f["bf"], blank_hz_last=f["bl"], blank_hz=f["bm"],
                             epg_hz_blank=f["em"], epg_hz_first=f["ef"], epg_hz_last=f["el"],
                             brain_settled=ok_b, epg_settled=ok_e, settled=ok_b and ok_e))
    return rows


# ---------------------------------------------------------------------------------------------
# statistics
# ---------------------------------------------------------------------------------------------
def holm(p):
    """heading_bump.ipynb cell 26."""
    p = np.asarray(p, float); m = len(p); o = np.argsort(p)
    adj = np.minimum(1, np.maximum.accumulate((m - np.arange(m)) * p[o]))
    out = np.empty(m); out[o] = adj
    return out


def bh(p):
    """heading_bump.ipynb cell 26."""
    p = np.asarray(p, float); m = len(p); o = np.argsort(p)
    adj = np.minimum(1, np.minimum.accumulate((p[o] * m / np.arange(1, m + 1))[::-1])[::-1])
    out = np.empty(m); out[o] = adj
    return out


def signflip_p(d):
    """heading_bump.ipynb cell 26: exact two-sided paired sign-flip test by enumerating all 2^n signs."""
    d = np.asarray(d, float)
    d = d[np.isfinite(d)]
    n = len(d)
    if n == 0 or np.all(d == 0):
        return 1.0
    signs = 1 - 2 * ((np.arange(2 ** n)[:, None] >> np.arange(n)) & 1)
    return float(np.mean(np.abs(signs @ d) >= abs(d.sum()) - 1e-9))


def signflip_p_int(d):
    """The same exact test for integer differences (spike counts), by counting sign patterns per sum
    instead of enumerating them, so 32 flies (2^32 patterns) stay cheap. Checked against
    `signflip_p` in the notebook."""
    d = np.asarray(d)
    assert np.all(d == np.round(d)), "signflip_p_int needs integer differences"
    a = np.abs(d.astype(np.int64))
    a = a[a > 0]
    if len(a) == 0:
        return 1.0
    total = int(a.sum())
    ways = np.zeros(2 * total + 1)
    ways[total] = 1.0
    for x in a:
        ways = np.roll(ways, x) + np.roll(ways, -x)    # no wrap-around: |sum| never exceeds total
    sums = np.arange(-total, total + 1)
    obs = abs(int(d.sum()))
    return float(ways[np.abs(sums) >= obs].sum() / ways.sum())


def wilcoxon_p(d):
    """sugar_feeding.ipynb cell 11 / apl_sparseness.ipynb cell 17: paired Wilcoxon, zero_method="zsplit"."""
    d = np.asarray(d, float)
    return float(stats.wilcoxon(d, zero_method="zsplit").pvalue) if (d != 0).any() else 1.0
