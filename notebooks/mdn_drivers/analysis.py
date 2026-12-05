"""Issue #86 MDN wiring and stimulation analysis helpers."""
import collections, csv, time
from pathlib import Path
import numpy as np
from scipy import sparse

N_SEEDS = 6
STRENGTHS = (0.25, 1.0)
BATCH = N_SEEDS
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
    # The screened population is all named (non-empty) cell types with a nonzero direct
    # or algebraic two-step signed path; rank is absolute net signed weight.
    candidates = set(direct) | set(indirect)
    candidates = {k for k in candidates if k[0] and k[1] in ('L','R')}
    ranks = []
    for typ, side in candidates:
        idx = group(brain, typ, side)
        if not len(idx): continue
        d = direct.get((typ,side), 0.0); t = indirect.get((typ,side), 0.0)
        ranks.append(dict(cell_type=typ, side=side, n=len(idx), direct_weight=d, two_step_weight=t,
                          rank_weight=max(abs(d),abs(t))))
    ranks.sort(key=lambda r:r['rank_weight'], reverse=True)
    return ranks, direct, indirect


def trial(brain, idx, amount, seeds=range(N_SEEDS), steps=STEPS):
    """Return per-seed group-mean Hz for MDN and known named partners."""
    targets = ['MDN','DNp09','MAN']
    present = {t:{side:group(brain,t,side) for side in 'LR'} for t in targets}
    present = {t:v for t,v in present.items() if any(len(x) for x in v.values())}
    read_idx = {f'{t}_{side}':x for t,v in present.items() for side,x in v.items() if len(x)}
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
    """Vectorized sign-stratified target permutation; preserves signed in/out degrees."""
    csc=W.tocsc(copy=True); n=csc.shape[0]; rng=np.random.default_rng(seed)
    for sign in (1,-1):
        mask=(csc.data>0) if sign>0 else (csc.data<0)
        cols=np.repeat(np.arange(n,dtype=np.int32),np.diff(csc.indptr))[mask]
        edges=np.flatnonzero(mask); targets=csc.indices[edges].copy()
        # Permute targets among all edges of this sign while keeping source-column blocks
        # and edge counts fixed. Vectorized O(E), never Python-per-edge.
        perm=rng.permutation(len(edges)); shuffled=targets[perm]
        selfloop=shuffled==cols
        if selfloop.any():
            ids=np.flatnonzero(selfloop)
            donors=rng.integers(0,len(edges),size=len(ids))
            bad=np.ones(len(ids),dtype=bool)
            # A vectorized two-edge switch moves each loop target to a different
            # source and gives the loop edge its donor's target. Target multiset is
            # unchanged, so signed in-degree is preserved too.
            for _ in range(10):
                dsrc=cols[donors]; dtgt=shuffled[donors]
                _, inverse, counts=np.unique(donors,return_inverse=True,return_counts=True)
                duplicate=counts[inverse]>1
                bad=(dsrc==cols[ids]) | (dtgt==cols[ids]) | np.isin(donors,ids) | duplicate
                if not bad.any(): break
                donors[bad]=rng.integers(0,len(edges),size=int(bad.sum()))
            if bad.any(): raise RuntimeError("could not find unique loop-repair donor edges")
            old_targets=shuffled[ids].copy()
            shuffled[ids]=shuffled[donors].copy()
            shuffled[donors]=old_targets
        if np.any(shuffled==cols): raise RuntimeError("self-loop remained after vectorized repair")
        csc.indices[edges]=shuffled
    csc.sort_indices()
    return csc.tocsr()


def summarize(samples):
    a=np.asarray(samples,float)
    return float(a.mean()), float(a.std(ddof=1)), float(a.std(ddof=1)/np.sqrt(len(a)))


def run_screen(brain,W,ranks,OUT):
    ct=brain.cell_type.astype(str); sc=brain.superclass.astype(str); sd=brain.side.astype(str)
    # Screen every reachable type above; simulate the top 12 unique types by the
    # largest absolute direct or two-step weight, testing each available soma side.
    score=collections.defaultdict(float)
    for r in ranks: score[r['cell_type']]=max(score[r['cell_type']],abs(r['direct_weight']),abs(r['two_step_weight']))
    top_types={t for t,_ in sorted(score.items(),key=lambda kv:kv[1],reverse=True)[:12]}
    selected={(t,side) for t in top_types for side in 'LR' if len(group(brain,t,side))}
    for k in [('LC16','L'),('LC16','R'),('DNpe023','L'),('DNpe023','R'),('DNp09','L'),('DNp09','R'),('MAN','L'),('MAN','R')]:
        if len(group(brain,*k)): selected.add(k)
    seeds=np.arange(N_SEEDS)
    # Pair each condition with a blank having the same seed and duration.
    # Include the simulation settings/readouts in the key so a future protocol
    # change cannot silently reuse an incompatible baseline.
    base={}
    def base_for(seed, n_steps):
        cache_key=(int(seed),int(n_steps),WARM,('MDN','DNp09','MAN'))
        if cache_key not in base:
            base[cache_key]=trial(brain,None,0.0,[int(seed)],steps=int(n_steps))
        return base[cache_key]
    rows=[]; rng=np.random.default_rng(86)
    for typ,side in sorted(selected):
        idx=group(brain,typ,side)
        if not len(idx): continue
        pool=np.flatnonzero((sc==sc[idx[0]]) & np.isin(sd,['L','R']))
        pool=np.setdiff1d(pool,idx,assume_unique=False)
        if len(pool)<len(idx): continue
        control=rng.choice(pool,len(idx),replace=False)
        for stim_name,stim_idx in [('candidate',idx),('same_superclass_random',control)]:
            for strength in STRENGTHS:
                rates=trial(brain,stim_idx,strength,seeds)
                for key,series in rates.items():
                    blanks=np.array([base_for(int(s),STEPS)[key][0] for s in seeds])
                    # each value is a paired per-seed mean cell rate difference
                    diffs=series-blanks
                    mean,sdv,sem=summarize(diffs)
                    rows.append(dict(cell_type=typ,side=side,n=len(idx),set=stim_name,strength=strength,
                                     readout=key,mean_delta_hz=mean,sd_hz=sdv,sem_hz=sem,
                                     seed_deltas=';'.join(f'{x:.4f}' for x in diffs),
                                     direct_weight=float(W[group(brain,key.split('_')[0],key[-1])][:,stim_idx].sum()) if key.startswith(('MDN_','DNp09_','MAN_')) else 0.0))
    # dedicated longer/stronger LC16 sweep with same-seed blanks
    for side in 'LR':
        idx=group(brain,'LC16',side)
        if not len(idx): continue
        for strength,steps in [(1.0,50),(2.0,50),(1.0,200),(2.0,200)]:
            rates=trial(brain,idx,strength,seeds,steps)
            for key,series in rates.items():
                diffs=series-np.array([base_for(int(s),steps)[key][0] for s in seeds])
                mean,sdv,sem=summarize(diffs)
                rows.append(dict(cell_type='LC16_deep_dive',side=side,n=len(idx),set='candidate',strength=f'{strength}_steps{steps}',readout=key,mean_delta_hz=mean,sd_hz=sdv,sem_hz=sem,seed_deltas=';'.join(f'{x:.4f}' for x in diffs),direct_weight=float(W[group(brain,'MDN',side)][:,idx].sum())))
    with open(OUT/'responses.csv','w',newline='',encoding='utf8') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    return rows

