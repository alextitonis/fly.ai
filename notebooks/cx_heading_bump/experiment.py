"""Analysis helpers for the MaleCNS central-complex heading-bump notebook."""
from __future__ import annotations

import time
import re
from dataclasses import dataclass

import numpy as np
from scipy import sparse


N_SEEDS = 6
N_WEDGES = 16
DT = 0.020


@dataclass
class Atlas:
    masks: dict[str, np.ndarray]
    indices: dict[str, np.ndarray]
    phase: np.ndarray
    wedge: np.ndarray
    pb_glomerulus: np.ndarray
    pb_columns: np.ndarray
    fb_columns: np.ndarray
    centers: np.ndarray
    instances: np.ndarray


def _type_mask(cell_type: np.ndarray, prefix: str) -> np.ndarray:
    names = cell_type.astype(str)
    if prefix == "EPG":
        return names == "EPG"
    if prefix == "PEN":
        return np.char.startswith(names, "PEN_")
    if prefix == "PFL":
        return np.char.startswith(names, "PFL")
    if prefix == "ER":
        return np.char.startswith(names, "ER")
    return names == prefix


def build_atlas(brain, instances: np.ndarray) -> Atlas:
    """Map EB sectors and retain each class's annotated PB/FB columns."""
    names = ("EPG", "PEN", "PEG", "PFL", "Delta7", "ER")
    masks = {name: _type_mask(brain.cell_type, name) for name in names}
    wedge = np.full(brain.n, -1, dtype=np.int16)
    instances = np.asarray(instances).astype(str)
    if len(instances) != brain.n:
        raise ValueError(f"expected {brain.n} MaleCNS instances, got {len(instances)}")
    pb_glomerulus = np.full(brain.n, "", dtype=object)
    pb_columns = np.full(brain.n, "", dtype=object)
    fb_columns = np.full(brain.n, "", dtype=object)
    for i, label in enumerate(instances):
        pb = re.search(r"\((PB[^)]+)\)", label)
        if pb:
            pb_glomerulus[i] = pb.group(1)
        suffix = label.split(")", 1)[1] if ")" in label else ""
        columns = re.findall(r"([LR])([1-9])", suffix)
        pb_columns[i] = ",".join(f"{side}{number}" for side, number in columns)
        fb = re.findall(r"(?:^|_)C([1-9])(?:_|$)", suffix)
        fb_columns[i] = ",".join(f"C{number}" for number in fb)
        kind = str(brain.cell_type[i])
        if kind == "EPG" or kind.startswith("PEN_") or kind == "PEG" or kind.startswith("ER"):
            # These instance suffixes identify EB sectors, e.g. EPG(PB08)_L7.
            m = re.search(r"_([LR])([1-8])$", label)
            sector = m.groups() if m else None
        elif kind.startswith("PFL") or kind == "Delta7":
            # Delta7 carries several PB glomeruli; PFL carries a PB column
            # plus an FB column (C1-C9). Use its first PB column as its
            # representative sector while preserving every parsed column.
            sector = columns[0] if columns else None
            if sector and int(sector[1]) > 8:
                sector = None
        else:
            sector = None
        if sector:
            wedge[i] = int(sector[1]) - 1 + (8 if sector[0] == "R" else 0)
    phase = np.full(brain.n, np.nan, dtype=np.float64)
    valid = wedge >= 0
    phase[valid] = (wedge[valid] + 0.5) * (2 * np.pi / N_WEDGES)
    centers = (np.arange(N_WEDGES) + 0.5) * (2 * np.pi / N_WEDGES)
    # ER instances carry only a hemisphere label, not an EB sector. Map each
    # ER neuron to the EPG sector receiving its strongest absolute ER output.
    epg_idx = np.flatnonzero(masks["EPG"] & valid & (pb_glomerulus != ""))
    er_idx = np.flatnonzero(masks["ER"])
    weights_matrix = sparse.csc_matrix((brain.weights, brain.indices, brain.indptr),
                                       shape=(brain.n, brain.n), copy=False)
    er_to_epg = weights_matrix[epg_idx, :][:, er_idx].tocoo()
    sector_strength = np.zeros((N_WEDGES, len(er_idx)), dtype=np.float64)
    np.add.at(sector_strength, (wedge[epg_idx[er_to_epg.row]], er_to_epg.col),
              np.abs(er_to_epg.data))
    er_mapped = sector_strength.sum(axis=0) > 0
    wedge[er_idx[er_mapped]] = np.argmax(sector_strength[:, er_mapped], axis=0)
    phase[er_idx[er_mapped]] = centers[wedge[er_idx[er_mapped]]]
    indices = {
        "EPG": epg_idx,
        "PEN": np.flatnonzero(masks["PEN"] & (pb_glomerulus != "")),
        "PEG": np.flatnonzero(masks["PEG"] & (pb_glomerulus != "")),
        "Delta7": np.flatnonzero(masks["Delta7"] & (pb_glomerulus != "") & (pb_columns != "")),
        "PFL": np.flatnonzero(masks["PFL"] & (pb_glomerulus != "") & (pb_columns != "") & (fb_columns != "")),
        "ER": er_idx[er_mapped],
    }
    for name in names[:-1]:
        if not len(indices[name]):
            raise ValueError(f"no {name} cells have parseable MaleCNS PB/column annotations")
    return Atlas(masks, indices, phase, wedge, pb_glomerulus, pb_columns, fb_columns,
                 centers, instances)


def csc(brain, indices: np.ndarray | None = None, weights: np.ndarray | None = None) -> sparse.csc_matrix:
    idx = brain.indices if indices is None else indices
    data = brain.weights if weights is None else weights
    return sparse.csc_matrix((data, idx, brain.indptr), shape=(brain.n, brain.n), copy=False)


def wedge_matrix(matrix: sparse.csc_matrix, atlas: Atlas, source: str, target: str,
                 absolute: bool = True) -> np.ndarray:
    """Weighted source-wedge to target-wedge adjacency (matrix rows are targets)."""
    src = atlas.indices[source]
    dst = atlas.indices[target]
    sub = matrix[dst, :][:, src]
    if absolute:
        sub = abs(sub)
    src_w = atlas.wedge[src]
    dst_w = atlas.wedge[dst]
    out = np.zeros((N_WEDGES, N_WEDGES), np.float64)
    coo = sub.tocoo()
    valid = (dst_w[coo.row] >= 0) & (src_w[coo.col] >= 0)
    np.add.at(out, (dst_w[coo.row[valid]], src_w[coo.col[valid]]), coo.data[valid])
    return out


def ring_analysis(brain, atlas: Atlas, targets: np.ndarray | None = None,
                  weights: np.ndarray | None = None) -> dict:
    """Aggregate signed EPG->(PEN/PEG/Delta7)->EPG paths and circular modes."""
    matrix = csc(brain, indices=targets, weights=weights)
    epg = atlas.indices["EPG"]
    intermediates = np.unique(np.concatenate([
        atlas.indices["PEN"], atlas.indices["PEG"], atlas.indices["Delta7"]
    ]))
    # W is target x source. Product is the two-edge EPG -> intermediate -> EPG path.
    first = matrix[intermediates, :][:, epg]
    second = matrix[epg, :][:, intermediates]
    loop = (second @ first).toarray()
    epg_wedge = atlas.wedge[epg]
    agg = np.zeros((N_WEDGES, N_WEDGES), np.float64)
    np.add.at(agg, (epg_wedge[:, None], epg_wedge[None, :]), loop)
    direct = wedge_matrix(matrix, atlas, "EPG", "EPG", absolute=False)
    total = agg + direct
    row_norm = np.abs(total).sum(axis=1)
    transition = np.divide(total, row_norm[:, None], out=np.zeros_like(total), where=row_norm[:, None] > 0)
    eig, vec = np.linalg.eig(transition)
    nontrivial = np.argsort(np.abs(eig - 1))[1:]
    k1 = np.exp(2j * np.pi * np.arange(N_WEDGES) / N_WEDGES)
    overlaps = np.abs(np.conj(k1) @ vec[:, nontrivial]) / N_WEDGES
    mode_pos = int(np.argmax(overlaps))
    mode_index = nontrivial[mode_pos]
    harmonic_energy = []
    for k in range(N_WEDGES // 2 + 1):
        harmonic_energy.append(float(np.abs(np.sum(total * np.exp(
            -1j * 2 * np.pi * k * (np.arange(N_WEDGES)[:, None] - np.arange(N_WEDGES)[None, :]) / N_WEDGES
        )))))
    scale = max(harmonic_energy[0], np.finfo(float).tiny)
    harmonic_ratio = np.asarray(harmonic_energy) / scale
    return {"matrix": total, "loop_matrix": agg, "direct_matrix": direct,
            "transition": transition, "eigenvalues": eig, "harmonic_ratio": harmonic_ratio,
            "rotational_eigenvalue": eig[mode_index], "rotational_overlap": float(overlaps[mode_pos]),
            "rotational_frequency_rad_step": float(np.angle(eig[mode_index])),
            "path_edges": int(first.nnz + second.nnz), "epg_count": len(epg),
            "intermediate_count": len(intermediates)}


def scramble_targets(brain, seed: int) -> dict[str, np.ndarray]:
    """Permute target labels within equal per-sign in-degree classes.

    A bijection cannot create duplicate edges. Equal-degree classes preserve
    each neuron's positive and negative in-degree; source columns remain fixed.
    """
    sources = _sources(brain)
    original = np.asarray(brain.indices)
    weights = np.asarray(brain.weights)
    rng = np.random.default_rng(seed)
    in_pos = np.bincount(original[weights > 0], minlength=brain.n)
    in_neg = np.bincount(original[weights < 0], minlength=brain.n)
    signature = in_pos.astype(np.int64) * (len(weights) + 1) + in_neg
    _, inverse = np.unique(signature, return_inverse=True)
    mapping = np.arange(brain.n, dtype=np.int32)
    grouped = np.argsort(inverse)
    group_counts = np.bincount(inverse)
    group_offsets = np.r_[0, np.cumsum(group_counts)]
    for group in np.flatnonzero(group_counts > 1):
        members = grouped[group_offsets[group]:group_offsets[group + 1]]
        members = members.astype(np.int32, copy=False)
        if len(members) > 1:
            mapping[members] = rng.permutation(members)
    targets = mapping[original]
    # Repair loops within each degree class, preserving the target-label bijection.
    offsets = np.r_[0, np.cumsum(np.bincount(original, minlength=brain.n))]
    order = np.argsort(original)
    sorted_sources = sources[order]
    for edge in np.flatnonzero(targets == sources):
        target = int(original[edge]); source = int(sources[edge])
        if mapping[target] != source:
            continue
        group = inverse[target]
        members = grouped[group_offsets[group]:group_offsets[group + 1]]
        incoming_target = sorted_sources[offsets[target]:offsets[target + 1]]
        for other_target in rng.choice(members, size=min(256, len(members)), replace=False):
            if other_target == target:
                continue
            incoming_other = sorted_sources[offsets[other_target]:offsets[other_target + 1]]
            if np.any(incoming_target == mapping[other_target]) or np.any(incoming_other == mapping[target]):
                continue
            mapping[target], mapping[other_target] = mapping[other_target], mapping[target]
            break
    targets = mapping[original]
    # If a singleton class prevents repair, use a same-sign double-edge swap.
    sign_pools = {sign: np.flatnonzero(np.sign(weights) == sign) for sign in (-1, 1)}
    for edge in np.flatnonzero(targets == sources):
        source = int(sources[edge])
        if targets[edge] != source:
            continue
        candidates = sign_pools[int(np.sign(weights[edge]))]
        for other in rng.choice(candidates, size=min(512, len(candidates)), replace=False):
            other_source, other_target = int(sources[other]), int(targets[other])
            if other == edge or other_source == source or other_target == source:
                continue
            source_edges = targets[brain.indptr[source]:brain.indptr[source + 1]]
            other_edges = targets[brain.indptr[other_source]:brain.indptr[other_source + 1]]
            if np.any(source_edges == other_target) or np.any(other_edges == source):
                continue
            targets[edge], targets[other] = other_target, source
            break
    # Keep each postsynaptic neuron's incoming L1 weight exactly normalized.
    original_abs = np.bincount(original, weights=np.abs(weights), minlength=brain.n)
    shuffled_abs = np.bincount(targets, weights=np.abs(weights), minlength=brain.n)
    scale = np.divide(original_abs, shuffled_abs, out=np.ones_like(original_abs), where=shuffled_abs > 0)
    shuffled_weights = weights * scale[targets]
    return {"targets": targets, "weights": shuffled_weights}


def assert_scramble_invariants(brain, scramble: dict[str, np.ndarray]) -> dict:
    targets, weights = scramble["targets"], scramble["weights"]
    sources = _sources(brain)
    original_targets = np.asarray(brain.indices)
    if not np.array_equal(np.bincount(targets, minlength=brain.n), np.bincount(original_targets, minlength=brain.n)):
        raise AssertionError("scramble changed total in-degree")
    original_sign, new_sign = np.sign(brain.weights), np.sign(weights)
    for sign in (-1, 1):
        if not np.array_equal(np.bincount(targets[original_sign == sign], minlength=brain.n),
                              np.bincount(original_targets[original_sign == sign], minlength=brain.n)):
            raise AssertionError(f"scramble changed {sign:+d} in-degree")
    if not np.array_equal(np.bincount(sources, minlength=brain.n), np.diff(brain.indptr)):
        raise AssertionError("scramble changed out-degree")
    if not np.array_equal(original_sign, new_sign):
        raise AssertionError("scramble changed edge signs")
    if np.any(targets == sources):
        raise AssertionError("scramble contains self-loops")
    keys = sources.astype(np.int64) * brain.n + targets
    if len(np.unique(keys)) != len(keys):
        raise AssertionError("scramble contains duplicate edges")
    old_norm = np.bincount(original_targets, weights=np.abs(brain.weights), minlength=brain.n)
    new_norm = np.bincount(targets, weights=np.abs(weights), minlength=brain.n)
    if not np.allclose(old_norm, new_norm, rtol=2e-5, atol=2e-7):
        raise AssertionError("scramble changed postsynaptic absolute-weight normalization")
    return {"edges": int(len(targets)), "out_degree_preserved": True,
            "in_degree_preserved_per_sign": True, "edge_signs_preserved": True,
            "postsynaptic_l1_preserved": True, "self_loops_after_shuffle": 0,
            "duplicate_edges_after_shuffle": 0}


def _sources(brain) -> np.ndarray:
    # Source index for each CSC edge; no Python-level loop over edges.
    return np.repeat(np.arange(brain.n, dtype=np.int32), np.diff(brain.indptr))


def simulate(brain, atlas: Atlas, seed: int, n_steps: int,
             pulse_idx: np.ndarray | None = None, pulse_amount: float = 1.0,
             sustained: tuple[np.ndarray, float, int] | None = None,
             targets: dict[str, np.ndarray] | None = None) -> dict:
    """Run the unmodified default FlyBrain dynamics and record EPG/PEN/ER spikes."""
    original_indices = brain.indices
    original_weights = brain.weights
    if targets is not None:
        brain.indices = targets["targets"]
        brain.weights = targets["weights"]
    try:
        brain.reset(seed)
        record_names = ("EPG", "PEN", "PEG", "PFL", "Delta7", "ER")
        rec = {name: np.zeros((n_steps, N_WEDGES), np.float32) for name in record_names}
        rec["PEN_spikes_total"] = np.zeros(n_steps, np.int32)
        t0 = time.perf_counter()
        for step in range(n_steps):
            inject = []
            if step == 0 and pulse_idx is not None and len(pulse_idx):
                inject.append((pulse_idx, pulse_amount))
            if sustained is not None and step >= sustained[2] and len(sustained[0]):
                inject.append((sustained[0], sustained[1]))
            fired = brain.step(inject=inject)
            rec["PEN_spikes_total"][step] = int(np.count_nonzero(atlas.masks["PEN"][fired]))
            for name in record_names:
                selected = fired[atlas.masks[name][fired] & (atlas.wedge[fired] >= 0)]
                if len(selected):
                    np.add.at(rec[name][step], atlas.wedge[selected], 1)
        rec["elapsed_s"] = time.perf_counter() - t0
        rec["seed"] = int(seed)
        rec["dt"] = float(brain.dt)
        return rec
    finally:
        brain.indices = original_indices
        brain.weights = original_weights


def circular_summary(counts: np.ndarray, centers: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    weights = np.maximum(np.asarray(counts, dtype=np.float64), 0)
    total = weights.sum(axis=1)
    z = weights @ np.exp(1j * centers)
    phase = np.mod(np.angle(z), 2 * np.pi)
    concentration = np.divide(np.abs(z), total, out=np.zeros_like(total), where=total > 0)
    width = np.sqrt(np.maximum(0, -2 * np.log(np.maximum(concentration, 1e-12))))
    width[total == 0] = np.nan
    phase[total == 0] = np.nan
    return phase, width, concentration


def state_metrics(record: dict, centers: np.ndarray, n_steps: int | None = None,
                  window_steps: int = 5, start_step: int = 5) -> dict:
    """Describe the absolute EPG population phase during a bump/drive condition."""
    n_steps = min(len(record["EPG"]), n_steps or len(record["EPG"]))
    n = (n_steps // window_steps) * window_steps
    counts = record["EPG"][:n].reshape(-1, window_steps, N_WEDGES).sum(axis=1)
    phase, width, concentration = circular_summary(counts, centers)
    active = (counts.sum(axis=1) >= 2) & (concentration >= 0.30)
    active &= np.arange(len(active)) * window_steps >= start_step
    angles = phase[active]
    t = (np.flatnonzero(active) + 0.5) * window_steps * DT
    if len(angles) >= 2:
        unwrapped = np.unwrap(angles)
        drift = float(np.polyfit(t, unwrapped, 1)[0] * 180 / np.pi)
        span = float((unwrapped[-1] - unwrapped[0]) * 180 / np.pi)
        phase_lock = float(np.abs(np.mean(np.exp(1j * angles))))
    else:
        drift, span, phase_lock = np.nan, np.nan, np.nan
    return {"state_persistence_s": float(active.sum() * window_steps * DT),
            "state_width_deg": float(np.degrees(np.nanmean(width[active]))) if active.any() else np.nan,
            "state_drift_deg_s": drift, "state_phase_span_deg": span,
            "state_phase_lock": phase_lock, "state_active_windows": int(active.sum())}


def landmark_pinning(record: dict, centers: np.ndarray, target_wedge: int,
                     n_steps: int = 100, start_step: int = 5) -> dict:
    """Measure active EPG phase distance to an anatomically annotated EB wedge."""
    n = min(n_steps, len(record["EPG"]))
    n = (n // 5) * 5
    counts = record["EPG"][:n].reshape(-1, 5, N_WEDGES).sum(axis=1)
    phase, _, concentration = circular_summary(counts, centers)
    active = (counts.sum(axis=1) >= 2) & (concentration >= 0.30)
    active &= np.arange(len(active)) * 5 >= start_step
    if not active.any():
        return {"pinning_distance_deg": np.nan, "pinning_active_windows": 0}
    delta = np.angle(np.exp(1j * (phase[active] - centers[target_wedge])))
    return {"pinning_distance_deg": float(np.degrees(np.mean(np.abs(delta)))),
            "pinning_active_windows": int(active.sum())}


def response_metrics(test: dict, blank: dict, atlas: Atlas, start_step: int = 0,
                     window_steps: int = 5) -> dict:
    """Seed-matched EPG excess, 100-ms-window bump width, persistence and drift."""
    n_steps = min(len(test["EPG"]), len(blank["EPG"]))
    raw = test["EPG"][:n_steps] - blank["EPG"][:n_steps]
    raw = np.maximum(raw, 0)
    n = (len(raw) // window_steps) * window_steps
    binned = raw[:n].reshape(-1, window_steps, N_WEDGES).sum(axis=1)
    phase, width, concentration = circular_summary(binned, atlas.centers)
    active = (binned.sum(axis=1) >= 2) & (concentration >= 0.30)
    active &= np.arange(len(active)) * window_steps >= start_step
    persistence_s = float(np.count_nonzero(active) * window_steps * DT)
    widths = width[active]
    phases = phase[active]
    t = (np.flatnonzero(active) + 0.5) * window_steps * DT
    if len(phases) >= 2:
        unwrapped = np.unwrap(phases)
        drift = float(np.polyfit(t, unwrapped, 1)[0] * 180 / np.pi)
        phase_span = float((unwrapped[-1] - unwrapped[0]) * 180 / np.pi)
    else:
        drift, phase_span = np.nan, np.nan
    return {"persistence_s": persistence_s,
            "width_deg": float(np.degrees(np.nanmean(widths))) if len(widths) else np.nan,
            "drift_deg_s": drift, "phase_span_deg": phase_span,
            "active_windows": int(np.count_nonzero(active)),
            "excess_spikes": int(raw.sum()), "time_s": (np.arange(len(raw)) + 1) * DT,
            "excess_by_wedge": raw, "binned_excess": binned,
            "bump_phase_rad": phase, "bump_width_rad": width,
            "bump_concentration": concentration}


def mean_sd(values) -> tuple[float, float]:
    v = np.asarray(values, dtype=float)
    v = v[np.isfinite(v)]
    if not len(v):
        return np.nan, np.nan
    return float(v.mean()), float(v.std(ddof=1)) if len(v) > 1 else 0.0


def stats_text(values, unit: str = "") -> str:
    mean, sd = mean_sd(values)
    return f"{mean:.3g} ± {sd:.2g}{(' ' + unit) if unit else ''} (mean ± sample SD; n={np.isfinite(values).sum()})"
