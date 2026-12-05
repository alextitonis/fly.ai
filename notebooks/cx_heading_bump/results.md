# Measured result

**Verdict:** a stable, rotatable EPG bump is not demonstrated under the operational criteria.
- Bump persistence: 0.583 ± 0.098 s (mean ± sample SD; n=6); width: 56.1 ± 7.6 deg (mean ± sample SD; n=6); EPG excess: 515 ± 46 (mean ± sample SD; n=6).
- Random-start persistence (3 draws/seed): 0.294 ± 0.12 s (mean ± sample SD; n=6); scrambled: 0.133 ± 0.052 s (mean ± sample SD; n=6).
- Paired persistence: bump minus random 0.289 ± 0.13 s (mean ± sample SD; n=6); bump minus scrambled 0.45 ± 0.1 s (mean ± sample SD; n=6).
- The scrambled graph did not persist longer in this run; the earlier longer-persistence observation was not reproduced.
- Signed loop diagnostic gain²·rho=0.526033; voltage retention over two 20 ms steps=0.67032; decayed loop estimate=0.35261 (below unity); PEN spikes after pulse by seed: {64: 2910, 217: 2428, 991: 2563, 1729: 2854, 4093: 2514, 8191: 2611}.
- Turning: 0 evaluable seed pairs; turning cannot be tested at this persistence.
- Local ER paired target-distance reduction vs pulse-alone: L -6.67 ± 30 deg (mean ± sample SD; n=4); R -16.6 ± 85 deg (mean ± sample SD; n=4).
- Signed spectrum/k=1 comparison: see ring_spectrum_summary.csv; scramble checks: {'edges': 25582938, 'out_degree_preserved': True, 'in_degree_preserved_per_sign': True, 'edge_signs_preserved': True, 'postsynaptic_l1_preserved': True, 'self_loops_after_shuffle': 0, 'duplicate_edges_after_shuffle': 0}.
- The 81k-row wedge-time-series CSV is not written; plotted traces are computed from in-memory seed-matched results.
- Limits: default 20 ms LIF with fixed weights and directly driven local ER subsets; no graded/conductance dynamics or biological calibration. The signed loop number is not a full stability proof.
