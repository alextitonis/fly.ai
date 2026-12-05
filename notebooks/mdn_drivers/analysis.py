"""Issue #86 MDN wiring and stimulation analysis helpers."""
import collections, csv
import numpy as np
from scipy import sparse

N_SEEDS = 6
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
    candidates = {k for k in candidates if k[0] and k[1] in ('L','R')}
    ranks = []
    for typ, side in candidates:
        idx = group(brain, typ, side)
        if not len(idx):
            continue
        d, t = direct.get((typ,side), 0.0), indirect.get((typ,side), 0.0)
        ranks.append(dict(cell_type=typ, side=side, n=len(idx), direct_weight=d,
                          two_step_weight=t, rank_weight=max(abs(d),abs(t))))
    ranks.sort(key=lambda r:r['rank_weight'], reverse=True)
    return ranks, direct, indirect


def trial(brain, idx, amount, seeds=range(N_SEEDS), steps=STEPS):
    """Return per-seed rates for named partners and VNC intrinsic/motor pools."""
    targets = ['MDN','DNp09','MAN']
    present = {t:{side:group(brain,t,side) for side in 'LR'} for t in targets}
    present = {t:v for t,v in present.items() if any(len(x) for x in v.values())}
    read_idx = {f'{t}_{side}':x for t,v in present.items() for side,x in v.items() if len(x)}
    sc, sd = brain.superclass.astype(str), brain.side.astype(str)
    for cls, label in [('vnc_motor','VNC_motor'),('vnc_intrinsic','VNC_intrinsic')]:
        for side in 'LR':
            x=np.flatnonzero((sc==cls)&(sd==side))
            if len(x): read_idx[f'{label}_{side}']=x
    allrows=np.concatenate(list(read_idx.values()))
    slot=np.full(brain.n,-1,np.int32);slot[allrows]=np.arange(len(allrows))
    out={k:np.zeros(len(seeds),float) for k in read_idx}
    for f,seed in enumerate(seeds):
        brain.reset(int(seed))
        for _ in range(WARM): brain.step()
        tallies=np.zeros(len(allrows),np.int32)
        for _ in range(steps):
            fired=brain.step(inject=[] if idx is None else [(idx,amount)])
            ss=slot[fired];ss=ss[ss>=0]
            if len(ss):np.add.at(tallies,ss,1)
        for key,x in read_idx.items():
            out[key][f]=tallies[slot[x]].mean()/(steps*brain.dt)
    return out


def scramble_csc(W, seed=20261205):
    """Sign-stratified target shuffle, then remove loops/duplicates and match row |w|."""
    original=W.tocsr(copy=True); original.sum_duplicates(); original.sort_indices()
    csc=original.tocsc(copy=True); n=csc.shape[0]; rng=np.random.default_rng(seed)
    for sign in (1,-1):
        mask=(csc.data>0) if sign>0 else (csc.data<0)
        cols=np.repeat(np.arange(n,dtype=np.int32),np.diff(csc.indptr))[mask]
        edges=np.flatnonzero(mask); targets=csc.indices[edges].copy()
        shuffled=targets[rng.permutation(len(edges))]
        selfloop=shuffled==cols
        if selfloop.any():
            ids=np.flatnonzero(selfloop)
            donors=rng.integers(0,len(edges),size=len(ids))
            for _ in range(30):
                dsrc=cols[donors]; dtgt=shuffled[donors]
                _, inverse, counts=np.unique(donors,return_inverse=True,return_counts=True)
                duplicate=counts[inverse]>1
                bad=(dsrc==cols[ids]) | (dtgt==cols[ids]) | np.isin(donors,ids) | duplicate
                if not bad.any(): break
                donors[bad]=rng.integers(0,len(edges),size=int(bad.sum()))
            if bad.any():
                # Any remaining diagonal targets are cleared below and row-renormalized.
                pass
            else:
                old_targets=shuffled[ids].copy()
                shuffled[ids]=shuffled[donors].copy()
                shuffled[donors]=old_targets
        csc.indices[edges]=shuffled
    raw=csc.tocsr(); before=int(raw.nnz)
    raw.sum_duplicates(); raw.setdiag(0); raw.eliminate_zeros(); raw.sort_indices()
    original_norm=np.asarray(abs(original).sum(axis=1)).ravel()
    scrambled_norm=np.asarray(abs(raw).sum(axis=1)).ravel()
    scale=np.divide(original_norm,scrambled_norm,out=np.ones_like(original_norm),where=scrambled_norm>0)
    raw=sparse.diags(scale)@raw
    raw=raw.tocsr();raw.sum_duplicates();raw.sort_indices()
    if np.any(raw.diagonal()!=0) or not raw.has_canonical_format:
        raise RuntimeError('scramble retained a self-loop or duplicate pair')
    actual=np.asarray(abs(raw).sum(axis=1)).ravel()
    if not np.allclose(actual,original_norm,rtol=1e-6,atol=1e-8):
        raise RuntimeError('scramble failed per-postsynaptic |w| normalization')
    raw.scramble_removed_pairs=before-raw.nnz
    return raw


def summarize(samples):
    a=np.asarray(samples,float)
    return float(a.mean()), float(a.std(ddof=1)), float(a.std(ddof=1)/np.sqrt(len(a)))


def run_screen(brain,W,ranks,OUT):
    """Stimulate the top 128 ranked type-sides plus named partners; use 3 random draws."""
    ct=brain.cell_type.astype(str); sc=brain.superclass.astype(str); sd=brain.side.astype(str)
    selected={(r['cell_type'],r['side']) for r in ranks[:TIER_SIZE]}
    named=('LC16','DNpe023','DNp09','MAN')
    for typ in named:
        for side in 'LR':
            if len(group(brain,typ,side)): selected.add((typ,side))
    seeds=np.arange(N_SEEDS)
    base={}
    def base_for(seed, n_steps):
        cache_key=(int(seed),int(n_steps),WARM,('MDN','DNp09','MAN','VNC_motor','VNC_intrinsic'))
        if cache_key not in base:
            base[cache_key]=trial(brain,None,0.0,[int(seed)],steps=int(n_steps))
        return base[cache_key]
    rows=[]; rng=np.random.default_rng(86)
    rank_map={(r['cell_type'],r['side']):i+1 for i,r in enumerate(ranks)}
    for typ,side in sorted(selected):
        idx=group(brain,typ,side)
        if not len(idx): continue
        superclasses=sorted(set(sc[idx])-set(['']))
        pool=np.flatnonzero(np.isin(sc,superclasses)&np.isin(sd,['L','R']))
        pool=np.setdiff1d(pool,idx,assume_unique=False)
        random_sets=[]
        if len(pool)>=len(idx):
            for draw in range(RANDOM_DRAWS):
                random_sets.append((f'same_superclass_random_{draw+1}',rng.choice(pool,len(idx),replace=False)))
        for stim_name,stim_idx in [('candidate',idx),*random_sets]:
            for strength in STRENGTHS:
                rates=trial(brain,stim_idx,strength,seeds)
                for key,series in rates.items():
                    blanks=np.array([base_for(int(s),STEPS)[key][0] for s in seeds])
                    diffs=series-blanks; mean,sdv,sem=summarize(diffs)
                    post=group(brain,key.split('_')[0],key[-1]) if key.startswith(('MDN_','DNp09_','MAN_')) else np.array([],dtype=int)
                    direct=float(W[post][:,stim_idx].sum()) if len(post) else 0.0
                    rows.append(dict(cell_type=typ,side=side,rank=rank_map.get((typ,side),''),n=len(idx),
                                     set=stim_name,strength=float(strength),steps=STEPS,readout=key,
                                     mean_delta_hz=mean,sd_hz=sdv,sem_hz=sem,
                                     seed_deltas=';'.join(f'{x:.6f}' for x in diffs),direct_weight=direct))
    # LC16 sub-saturation and longer-duration dose response (typed strength/steps columns).
    for side in 'LR':
        idx=group(brain,'LC16',side)
        if not len(idx): continue
        for strength,steps in [(0.0,50),(0.1,50),(0.25,50),(0.5,50),(0.75,50),(1.0,50),(2.0,50),(0.1,200),(0.25,200),(0.5,200),(0.75,200),(1.0,200),(2.0,200)]:
            rates=trial(brain,idx,strength,seeds,steps)
            for key,series in rates.items():
                diffs=series-np.array([base_for(int(s),steps)[key][0] for s in seeds])
                mean,sdv,sem=summarize(diffs)
                rows.append(dict(cell_type='LC16_deep_dive',side=side,rank='',n=len(idx),set='candidate',
                                 strength=float(strength),steps=int(steps),readout=key,mean_delta_hz=mean,
                                 sd_hz=sdv,sem_hz=sem,seed_deltas=';'.join(f'{x:.6f}' for x in diffs),
                                 direct_weight=float(W[group(brain,'MDN',side)][:,idx].sum())))
    fields=['cell_type','side','rank','n','set','strength','steps','readout','mean_delta_hz','sd_hz','sem_hz','seed_deltas','direct_weight']
    with open(OUT/'responses.csv','w',newline='',encoding='utf8') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
    return rows
