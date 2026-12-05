# Measured result

**Verdict:** a stable, rotatable EPG bump is not demonstrated as stable and rotatable under the stated operational criteria.
- Stable: 0/6 seeds had >=2.4 s of detected windows in a 3.0 s observation.
- Opposite turn: 0/0 evaluable paired seeds had opposite PEN-L/R phase-drift changes; no measurable paired rotation means turning was not established.
- Start persistence: 0.667 ± 0.16 s (mean ± sample SD; n=6); width: 55.6 ± 5.8 deg (mean ± sample SD; n=6); drift: 47 ± 1.1e+02 deg/s (mean ± sample SD; n=6).
- ER-L absolute phase drift: 33.5 ± 94 deg/s (mean ± sample SD; n=6); ER-R: 104 ± 2.1e+02 deg/s (mean ± sample SD; n=6); ER drive lowered absolute drift in 2/3 evaluable L and 0/3 evaluable R seeds.
- Matched-control excesses are in seed_metrics.csv; absolute phase dynamics are in state_metrics.csv and state_summary.csv; spatial excess traces are in seed_wedge_timeseries.csv.
- The signed-weight/in-out-degree-preserving shuffle plus invariant checks took 0.871 s on 25,582,938 edges.
- Coarse loop relative circular harmonic: k=1 0.122, k=2 0.401; eigenvalues are real in this aggregation, with no dominant smooth rotational mode.
- Limits: default 20 ms LIF, fixed weights, tonic/noise; no graded or conductance dynamics. ER was directly stimulated; this does not establish natural visual routing or learned landmark pinning.
