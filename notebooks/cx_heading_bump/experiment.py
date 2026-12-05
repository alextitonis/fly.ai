"""Analysis helpers for the MaleCNS central-complex heading-bump notebook."""
from __future__ import annotations

import time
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
    centers: np.ndarray
    pca_center: np.ndarray
    pca_basis: np.ndarray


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


def build_atlas(brain) -> Atlas:
    """Use MaleCNS coordinates to define a shared, reproducible angular phase."""
    names = ("EPG", "PEN", "PEG", "PFL", "Delta7", "ER")
    masks = {name: _type_mask(brain.cell_type, name) for name in names}
    xyz = np.asarray(brain.positions, dtype=np.float64)
    epg_xyz = xyz[masks["EPG"]]
    finite = np.isfinite(epg_xyz).all(axis=1)
    epg_center = np.median(epg_xyz[finite], axis=0)
    centered = epg_xyz[finite] - epg_center
    _, _, vt = np.linalg.svd(centered, full_matrices=False)
    basis = vt[:2].T
    # Fix the arbitrary PCA orientation deterministically using the largest component.
    for j in range(2):
        k = int(np.argmax(np.abs(basis[:, j])))
        if basis[k, j] < 0:
            basis[:, j] *= -1
    projected = (xyz - epg_center) @ basis
    phase = np.mod(np.arctan2(projected[:, 1], projected[:, 0]), 2 * np.pi)
    finite_all = np.isfinite(xyz).all(axis=1)
    wedge = np.full(len(xyz), -1, dtype=np.int16)
    wedge[finite_all] = np.floor(phase[finite_all] * N_WEDGES / (2 * np.pi)).astype(np.int16) % N_WEDGES
    centers = (np.arange(N_WEDGES) + 0.5) * (2 * np.pi / N_WEDGES)
    indices = {name: np.flatnonzero(mask) for name, mask in masks.items()}
    return Atlas(masks, indices, phase, wedge, centers, epg_center, basis)


def csc(brain, indices: np.ndarray | None = None) -> sparse.csc_matrix:
    idx = brain.indices if indices is None else indices
    return sparse.csc_matrix((brain.weights, idx, brain.indptr), shape=(brain.n, brain.n), copy=False)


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


def ring_analysis(brain, atlas: Atlas) -> dict:
    """Aggregate EPG->(PEN/PEG/Delta7)->EPG connectivity and its circular modes."""
    matrix = csc(brain)
    epg = atlas.indices["EPG"]
    intermediates = np.unique(np.concatenate([
        atlas.indices["PEN"], atlas.indices["PEG"], atlas.indices["Delta7"]
    ]))
    # W is target x source. Product is the two-edge EPG -> intermediate -> EPG path.
    first = abs(matrix[intermediates, :][:, epg])
    second = abs(matrix[epg, :][:, intermediates])
    loop = (second @ first).toarray()
    epg_wedge = atlas.wedge[epg]
    agg = np.zeros((N_WEDGES, N_WEDGES), np.float64)
    np.add.at(agg, (epg_wedge[:, None], epg_wedge[None, :]), loop)
    direct = wedge_matrix(matrix, atlas, "EPG", "EPG")
    total = agg + direct
    row_sum = total.sum(axis=1)
    transition = np.divide(total, row_sum[:, None], out=np.zeros_like(total), where=row_sum[:, None] > 0)
    eig = np.linalg.eigvals(transition)
    harmonic_energy = []
    for k in range(N_WEDGES // 2 + 1):
        harmonic_energy.append(float(np.abs(np.sum(total * np.exp(
            -1j * 2 * np.pi * k * (np.arange(N_WEDGES)[:, None] - np.arange(N_WEDGES)[None, :]) / N_WEDGES
        )))))
    scale = max(harmonic_energy[0], np.finfo(float).tiny)
    harmonic_ratio = np.asarray(harmonic_energy) / scale
    return {"matrix": total, "loop_matrix": agg, "direct_matrix": direct,
            "transition": transition, "eigenvalues": eig, "harmonic_ratio": harmonic_ratio,
            "path_edges": int(first.nnz + second.nnz), "epg_count": len(epg),
            "intermediate_count": len(intermediates)}


def scramble_targets(brain, seed: int) -> np.ndarray:
    """Shuffle edge targets in place on a copy: exact per-neuron degree and sign preservation."""
    targets = np.array(brain.indices, copy=True)
    np.random.default_rng(seed).shuffle(targets)
    return targets


def assert_scramble_invariants(brain, targets: np.ndarray) -> dict:
    original_targets = np.asarray(brain.indices)
    if not np.array_equal(np.bincount(targets, minlength=brain.n),
                          np.bincount(original_targets, minlength=brain.n)):
        raise AssertionError("scramble changed a neuron's in-degree")
    # Source columns and edge weights stay in place, preserving every out-degree,
    # synaptic sign, and edge weight while only endpoints move.
    return {"edges": int(len(targets)), "out_degree_preserved": True,
            "in_degree_preserved": True, "edge_signs_preserved": True,
            "self_loops_after_shuffle": int(np.count_nonzero(_sources(brain) == targets))}


def _sources(brain) -> np.ndarray:
    # Source index for each CSC edge; no Python-level loop over edges.
    return np.repeat(np.arange(brain.n, dtype=np.int32), np.diff(brain.indptr))


def simulate(brain, atlas: Atlas, seed: int, n_steps: int,
             pulse_idx: np.ndarray | None = None, pulse_amount: float = 1.0,
             sustained: tuple[np.ndarray, float, int] | None = None,
             targets: np.ndarray | None = None, record_all: bool = False) -> dict:
    """Run the unmodified default FlyBrain dynamics and record EPG/PEN/ER spikes."""
    original_indices = brain.indices
    if targets is not None:
        brain.indices = targets
    try:
        brain.reset(seed)
        record_names = ("EPG", "PEN", "PEG", "PFL", "Delta7", "ER")
        rec = {name: np.zeros((n_steps, N_WEDGES), np.float32) for name in record_names}
        t0 = time.perf_counter()
        for step in range(n_steps):
            inject = []
            if step == 0 and pulse_idx is not None and len(pulse_idx):
                inject.append((pulse_idx, pulse_amount))
            if sustained is not None and step >= sustained[2] and len(sustained[0]):
                inject.append((sustained[0], sustained[1]))
            fired = brain.step(inject=inject)
            for name in record_names:
                selected = fired[atlas.masks[name][fired]]
                if len(selected):
                    np.add.at(rec[name][step], atlas.wedge[selected], 1)
        rec["elapsed_s"] = time.perf_counter() - t0
        rec["seed"] = int(seed)
        rec["dt"] = float(brain.dt)
        if record_all:
            return rec
        return rec
    finally:
        brain.indices = original_indices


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
