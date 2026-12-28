"""Issue #86 MDN wiring and stimulation analysis helpers."""
import collections, csv
import numpy as np
from scipy import sparse
from scipy.stats import wilcoxon

BATCH_SIZE = 16
N_SEEDS = 2          # 2 seeds * batch=16 = 32 paired flies per condition
N_FLIES = BATCH_SIZE * N_SEEDS
STRENGTHS = (0.25, 1.0)
TIER_SIZE = 128
RANDOM_DRAWS = 3
WARM = 10
STEPS = 50


def group(brain, typ, side):
    return brain.cells([typ], side=side)


def type_weights(W, pre_types, ct, sd):
    agg = collections.defaultdict(float)
    for i in np.flatnonzero(pre_types):
        agg[(ct[i], sd[i])] += float(pre_types[i])
    return dict(agg)


def screen_mdn(brain, W):
    ct, sd = brain.cell_type.astype(str), brain.side.astype(str)
    post = np.r_[group(brain, 'MDN', 'L'), group(brain, 'MDN', 'R')]
    row = np.asarray(W[post].sum(axis=0)).ravel()
    two = (sparse.csr_matrix(row) @ W).toarray().ravel()
    direct = type_weights(W, row, ct, sd)
    indirect = type_weights(W, two, ct, sd)
    candidates = set(direct) | set(indirect)
    candidates = {k for k in candidates if k[0] and k[1] in ('L', 'R')}
    ranks = []
    for typ, side in candidates:
        idx = group(brain, typ, side)
        if not len(idx):
            continue
        d, t = direct.get((typ, side), 0.0), indirect.get((typ, side), 0.0)
        ranks.append(dict(cell_type=typ, side=side, n=len(idx), direct_weight=d,
                          two_step_weight=t, rank_weight=max(abs(d), abs(t))))
    # Deterministic tie-break: candidates come from a set, whose iteration
    # order varies with hash randomization, so equal rank_weight entries
    # (and the top-TIER_SIZE cut in run_screen) must not depend on it.
    ranks.sort(key=lambda r: (-r['rank_weight'], r['cell_type'], r['side']))
    return ranks, direct, indirect


def mdn_vnc_target_rows(brain, W):
    """MDN's direct VNC targets grouped by (superclass, cell type, side).

    Grouping by (cell type, side) alone merges the untyped ('') cells of both
    VNC superclasses into one row labelled with the first cell's superclass,
    and restricting sides to L/R drops VNC targets on any other side. Group
    by superclass as well and keep every side present, so the rows sum to the
    per-superclass outgoing totals.
    """
    ct, sd, sc = brain.cell_type.astype(str), brain.side.astype(str), brain.superclass.astype(str)
    mdn = np.r_[group(brain, 'MDN', 'L'), group(brain, 'MDN', 'R')]
    outgoing = np.asarray(W[:, mdn].sum(axis=1)).ravel()
    vnc_mask = np.isin(sc, ['vnc_intrinsic', 'vnc_motor'])
    rows = []
    for superclass in ('vnc_intrinsic', 'vnc_motor'):
        for typ in sorted(set(ct[vnc_mask & (sc == superclass)])):
            for side in sorted(set(sd[vnc_mask & (sc == superclass) & (ct == typ)])):
                idx = np.flatnonzero(vnc_mask & (sc == superclass) & (ct == typ) & (sd == side))
                weight = float(outgoing[idx].sum())
                if len(idx) and weight != 0:
                    rows.append(dict(cell_type=typ, side=side, superclass=superclass, n=len(idx),
                                     direct_signed_weight=weight,
                                     absolute_weight=float(np.abs(W[idx][:, mdn].data).sum())))
    rows.sort(key=lambda r: abs(r['direct_signed_weight']), reverse=True)
    return rows


def mdn_vnc_readout_indices(brain, W, top_k=40):
    """Build direct MDN->VNC and two-step MDN->VNC motor readout index sets."""
    sc = brain.superclass.astype(str)
    mdn = np.r_[group(brain, 'MDN', 'L'), group(brain, 'MDN', 'R')]
    outgoing = np.asarray(W[:, mdn].sum(axis=1)).ravel()
    vnc_mask = np.isin(sc, ['vnc_intrinsic', 'vnc_motor'])
    direct_pos = np.flatnonzero(vnc_mask & (outgoing > 0))
    direct_order = direct_pos[np.argsort(outgoing[direct_pos])[::-1]]
    direct_top = direct_order[:min(top_k, len(direct_order))]

    # Two-step outgoing weight from MDN to VNC motor neurons.
    two_step = np.asarray(W @ outgoing).ravel()
    motor_mask = (sc == 'vnc_motor')
    motor_pos = np.flatnonzero(motor_mask & (two_step > 0))
    motor_order = motor_pos[np.argsort(two_step[motor_pos])[::-1]]
    motor_top = motor_order[:min(top_k, len(motor_order))]

    readouts = {}
    if len(direct_top):
        readouts[f'MDN_direct_VNC_top{len(direct_top)}'] = direct_top
    if len(direct_order):
        readouts['MDN_direct_VNC_all'] = direct_order
    if len(motor_top):
        readouts[f'MDN_2step_VNC_motor_top{len(motor_top)}'] = motor_top
    return readouts


def _build_readouts(brain, extra_readouts=None):
    targets = ['MDN', 'DNp09', 'MAN']
    present = {t: {side: group(brain, t, side) for side in 'LR'} for t in targets}
    present = {t: v for t, v in present.items() if any(len(x) for x in v.values())}
    read_idx = {f'{t}_{side}': x for t, v in present.items() for side, x in v.items() if len(x)}
    sc, sd = brain.superclass.astype(str), brain.side.astype(str)
    for cls, label in [('vnc_motor', 'VNC_motor'), ('vnc_intrinsic', 'VNC_intrinsic')]:
        for side in 'LR':
            x = np.flatnonzero((sc == cls) & (sd == side))
            if len(x):
                read_idx[f'{label}_{side}'] = x
    if extra_readouts:
        for k, x in extra_readouts.items():
            if len(x):
                read_idx[k] = np.asarray(x, dtype=np.int64)
    return read_idx


def trial(brain, idx, amount, seeds=range(N_SEEDS), steps=STEPS, extra_readouts=None):
    """Return per-fly firing rates (len(seeds) * brain.batch) for each readout."""
    read_idx = _build_readouts(brain, extra_readouts=extra_readouts)
    B = int(brain.batch)
    n_flies = len(seeds) * B
    out = {k: np.zeros(n_flies, float) for k in read_idx}
    inv_dur = 1.0 / (steps * brain.dt)
    # Precompute membership masks only for readout neurons for fast vectorized counting.
    allrows = np.unique(np.concatenate(list(read_idx.values())))
    slot = np.full(brain.n, -1, np.int32)
    slot[allrows] = np.arange(len(allrows), dtype=np.int32)
    key_slots = {k: slot[x] for k, x in read_idx.items()}
    key_norm = {k: inv_dur / len(x) for k, x in read_idx.items()}

    for s_i, seed in enumerate(seeds):
        brain.reset(int(seed))
        for _ in range(WARM):
            brain.step()
        tallies = np.zeros((B, len(allrows)), np.int32)
        for _ in range(steps):
            fired = brain.step(inject=[] if idx is None else [(idx, amount)])
            if B == 1:
                ss = slot[fired]
                ss = ss[ss >= 0]
                if len(ss):
                    np.add.at(tallies[0], ss, 1)
            else:
                for b_i, fb in enumerate(fired):
                    if len(fb):
                        ss = slot[fb]
                        ss = ss[ss >= 0]
                        if len(ss):
                            np.add.at(tallies[b_i], ss, 1)
        offset = s_i * B
        for key, ks in key_slots.items():
            out[key][offset:offset + B] = tallies[:, ks].sum(axis=1) * key_norm[key]
    return out


def wilcoxon_p(samples):
    """Two-sided Wilcoxon signed-rank p-value against zero, guarding zero-variance/all-zero."""
    a = np.asarray(samples, float)
    nonzero = a[a != 0.0]
    if len(nonzero) == 0:
        return 1.0
    # Guard constant nonzero deltas (zero variance): exact two-sided sign-flip p = 2 * 0.5^n.
    if np.ptp(nonzero) == 0.0:
        return float(min(1.0, 2.0 * (0.5 ** len(nonzero))))
    res = wilcoxon(a, zero_method='wilcox', alternative='two-sided', method='auto')
    p = float(res.pvalue)
    return 1.0 if not np.isfinite(p) else p


def holm_adjust(p_values):
    """Step-down Holm-Bonferroni family-wise error adjustment."""
    m = len(p_values)
    if m == 0:
        return []
    order = np.argsort(p_values)
    adj = [1.0] * m
    running = 0.0
    for rank_i, ix in enumerate(order):
        val = min(1.0, (m - rank_i) * float(p_values[ix]))
        running = max(running, val)
        adj[ix] = running
    return adj


def scramble_csc(W, seed=20261205):
    """Sign-stratified target shuffle, then remove loops/duplicates and match row |w|."""
    original = W.tocsr(copy=True); original.sum_duplicates(); original.sort_indices()
    csc = original.tocsc(copy=True); n = csc.shape[0]; rng = np.random.default_rng(seed)
    for sign in (1, -1):
        mask = (csc.data > 0) if sign > 0 else (csc.data < 0)
        cols = np.repeat(np.arange(n, dtype=np.int32), np.diff(csc.indptr))[mask]
        edges = np.flatnonzero(mask); targets = csc.indices[edges].copy()
        shuffled = targets[rng.permutation(len(edges))]
        selfloop = shuffled == cols
        if selfloop.any():
            ids = np.flatnonzero(selfloop)
            donors = rng.integers(0, len(edges), size=len(ids))
            for _ in range(30):
                dsrc = cols[donors]; dtgt = shuffled[donors]
                _, inverse, counts = np.unique(donors, return_inverse=True, return_counts=True)
                duplicate = counts[inverse] > 1
                bad = (dsrc == cols[ids]) | (dtgt == cols[ids]) | np.isin(donors, ids) | duplicate
                if not bad.any():
                    break
                donors[bad] = rng.integers(0, len(edges), size=int(bad.sum()))
            if not bad.any():
                old_targets = shuffled[ids].copy()
                shuffled[ids] = shuffled[donors].copy()
                shuffled[donors] = old_targets
        csc.indices[edges] = shuffled
    raw = csc.tocsr(); before = int(raw.nnz)
    raw.sum_duplicates(); raw.setdiag(0); raw.eliminate_zeros(); raw.sort_indices()
    original_norm = np.asarray(abs(original).sum(axis=1)).ravel()
    scrambled_norm = np.asarray(abs(raw).sum(axis=1)).ravel()
    scale = np.divide(original_norm, scrambled_norm, out=np.ones_like(original_norm), where=scrambled_norm > 0)
    raw = sparse.diags(scale) @ raw
    raw = raw.tocsr(); raw.sum_duplicates(); raw.sort_indices()
    if np.any(raw.diagonal() != 0) or not raw.has_canonical_format:
        raise RuntimeError('scramble retained a self-loop or duplicate pair')
    actual = np.asarray(abs(raw).sum(axis=1)).ravel()
    if not np.allclose(actual, original_norm, rtol=1e-6, atol=1e-8):
        raise RuntimeError('scramble failed per-postsynaptic |w| normalization')
    raw.scramble_removed_pairs = before - raw.nnz
    return raw


def summarize(samples):
    a = np.asarray(samples, float)
    if len(a) <= 1:
        return float(a.mean()) if len(a) else 0.0, 0.0, 0.0
    sdv = float(a.std(ddof=1))
    return float(a.mean()), sdv, float(sdv / np.sqrt(len(a)))


def run_screen(brain, W, ranks, OUT, extra_readouts=None):
    """Stimulate top-128 ranked type-sides + named partners; 3 random draws excluding MDN/DNp09/MAN."""
    sc = brain.superclass.astype(str); sd = brain.side.astype(str)
    selected = {(r['cell_type'], r['side']) for r in ranks[:TIER_SIZE]}
    named = ('LC16', 'DNpe023', 'DNp09', 'MAN')
    for typ in named:
        for side in 'LR':
            if len(group(brain, typ, side)):
                selected.add((typ, side))
    # Exclude MDN, DNp09, and MAN from every random control pool.
    excluded_named = np.unique(np.concatenate([
        group(brain, t, s) for t in ('MDN', 'DNp09', 'MAN') for s in 'LR'
    ])) if any(len(group(brain, t, s)) for t in ('MDN', 'DNp09', 'MAN') for s in 'LR') else np.array([], dtype=int)

    seeds = np.arange(N_SEEDS)
    base = {}

    def base_for(n_steps):
        cache_key = (int(n_steps), WARM, tuple(sorted((extra_readouts or {}).keys())))
        if cache_key not in base:
            base[cache_key] = trial(brain, None, 0.0, seeds, steps=int(n_steps), extra_readouts=extra_readouts)
        return base[cache_key]

    rows = []; rng = np.random.default_rng(86)
    rank_map = {(r['cell_type'], r['side']): i + 1 for i, r in enumerate(ranks)}
    for typ, side in sorted(selected):
        idx = group(brain, typ, side)
        if not len(idx):
            continue
        superclasses = sorted(set(sc[idx]) - {''})
        pool = np.flatnonzero(np.isin(sc, superclasses) & np.isin(sd, ['L', 'R']))
        pool = np.setdiff1d(pool, np.union1d(idx, excluded_named), assume_unique=False)
        random_sets = []
        if len(pool) >= len(idx):
            for draw in range(RANDOM_DRAWS):
                random_sets.append((f'same_superclass_random_{draw + 1}', rng.choice(pool, len(idx), replace=False)))
        for stim_name, stim_idx in [('candidate', idx), *random_sets]:
            for strength in STRENGTHS:
                rates = trial(brain, stim_idx, strength, seeds, steps=STEPS, extra_readouts=extra_readouts)
                blanks_map = base_for(STEPS)
                for key, series in rates.items():
                    diffs = series - blanks_map[key]
                    mean, sdv, sem = summarize(diffs)
                    post = group(brain, key.split('_')[0], key[-1]) if key.startswith(('MDN_', 'DNp09_', 'MAN_')) and key[-1] in 'LR' else np.array([], dtype=int)
                    direct = float(W[post][:, stim_idx].sum()) if len(post) else 0.0
                    rows.append(dict(cell_type=typ, side=side, rank=rank_map.get((typ, side), ''), n=len(idx),
                                     set=stim_name, strength=float(strength), steps=STEPS, readout=key,
                                     mean_delta_hz=mean, sd_hz=sdv, sem_hz=sem,
                                     seed_deltas=';'.join(f'{x:.6f}' for x in diffs), direct_weight=direct))
    # LC16 sub-saturation and longer-duration dose response (typed strength/steps columns).
    for side in 'LR':
        idx = group(brain, 'LC16', side)
        if not len(idx):
            continue
        for strength, steps in [(0.0, 50), (0.1, 50), (0.25, 50), (0.5, 50), (0.75, 50), (1.0, 50), (2.0, 50),
                                (0.1, 200), (0.25, 200), (0.5, 200), (0.75, 200), (1.0, 200), (2.0, 200)]:
            rates = trial(brain, idx, strength, seeds, steps=steps, extra_readouts=extra_readouts)
            blanks_map = base_for(steps)
            for key, series in rates.items():
                diffs = series - blanks_map[key]
                mean, sdv, sem = summarize(diffs)
                rows.append(dict(cell_type='LC16_deep_dive', side=side, rank='', n=len(idx), set='candidate',
                                 strength=float(strength), steps=int(steps), readout=key, mean_delta_hz=mean,
                                 sd_hz=sdv, sem_hz=sem, seed_deltas=';'.join(f'{x:.6f}' for x in diffs),
                                 direct_weight=float(W[group(brain, 'MDN', side)][:, idx].sum())))
    fields = ['cell_type', 'side', 'rank', 'n', 'set', 'strength', 'steps', 'readout',
              'mean_delta_hz', 'sd_hz', 'sem_hz', 'seed_deltas', 'direct_weight']
    with open(OUT / 'responses.csv', 'w', newline='', encoding='utf8') as f:
        w = csv.DictWriter(f, fieldnames=fields); w.writeheader(); w.writerows(rows)
    return rows

