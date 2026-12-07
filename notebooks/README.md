# Notebook index

One row per notebook in this folder: the question it asks, the verdict in one
line, the paper it compares with, its runtime, and what it needs to run.

Verdicts use one of `reproduces`, `partly`, `fails`, `not demonstrated`.
Every verdict and number below comes from that notebook's committed outputs —
quoted, not summarised from the description. Where a notebook prints no total
runtime, the runtime column says so instead of inventing one.

Note: this index lists the 13 notebooks on `main` at the time of writing
(issue #201 says 14; the directory holds 13 `.ipynb` files).

| Notebook | Question | Verdict | Paper | Runtime | Needs |
|---|---|---|---|---|---|
| `antennal_grooming.ipynb` | Does Shiu et al. 2024 (JO-CE → antennal grooming circuit) reproduce on MaleCNS? | partly — JO-CE → aBN1 reproduces (0.12 → 12.94 Hz, Δ +12.81, z 98 at strength 1.0); aDN1/aDN2 move only weakly, on the opposite side (Δ +2.53 / +2.16 Hz) | Shiu et al. 2024, *Nature* 634:210–219 | CPU; no total printed (dose sweep 49 s, baseline 11 s) | brain data only (`flybrain download`) |
| `apl_sparseness.ipynb` | Does the brain's own APL neuron make the Kenyon cells sparse (5–10% responding)? | partly — APL as wired cannot (99.4% of KCs per step at gain ×1); scaling APL's output ×12–×16 gives 8–9% responding at 0.3 V, but MBON rest rates fall from 46 Hz to ~3 Hz | Lin et al. 2014, *Nat. Neurosci.*; Papadopoulou et al. 2011, *Science*; Honegger et al. 2011 | 11.5 min total (macOS arm, 8 numba threads, CPU) | brain data only |
| `escape_response.ipynb` | How does the giant fiber (DNp01) respond to looming-detector (LC4 / LPLC2) input — probability, latency, side? | not demonstrated — no paper claim tested; curve measured: P(DNp01 fires in 0.5 s) rises from 0.16 at rest to 1.00 at ≥0.03 V, side-specific; a size-matched random visual-projection control stays at ~0.09–0.13 | — (related: Ache et al. 2019, cited for looming variables) | CPU; 654 s for the 121-condition main sweep | brain data only |
| `grooming_silencing.ipynb` | Which cells are needed for the antennal grooming output (Shiu et al.'s silencing screen)? | partly — aBN1 is the bottleneck (silencing it removes 82% of aDN1 R's and 98% of aDN2 R's evoked response); 2 of Shiu et al.'s 3 non-JON aDN1 hits reproduce; no single JO-CE cell is needed | Shiu et al. 2024 | 68.1 min total (CPU, arm, 8 numba threads) | brain data only |
| `heading_bump.ipynb` | Does the E-PG ring hold a heading bump and turn it? | fails — a bump forms only while driven (PVA length +0.56 ± 0.16 above blank at 1.0 V) and is gone 0.5 s later (+0.02 ± 0.09); P-EN shifts it by only ±1.8°, no rotation | — (ring-attractor model; no single paper) | 85.2 min total (CPU, macOS arm64, 10 numba threads) | brain data + raw annotations (downloaded automatically) |
| `quickstart.ipynb` | Demo: poke a real fly brain — does the wiring carry a looming signal to the escape neuron, and a chase signal to the steering neuron? | not demonstrated — demo notebook, no claim tested; left LC4/LPLC2 drive the left giant fiber, and left LC10a drives left DNa02 (chase: L 4.4 vs R 0.0 spikes) | — (MaleCNS v1.0; Berg et al. 2026, *Cell*) | not printed; saved run on CUDA | brain data only |
| `reservoir.ipynb` | Does the connectome's wiring help as a reservoir for handwritten digits? | fails — Kenyon-cell readout 0.092 ± 0.006 (chance); Erdős–Rényi random network 0.674 ± 0.011; raw pixels 0.942 | — (reservoir computing; no single paper) | ≈23 min summed over 9 runs (CUDA, not CPU) | brain data only + scikit-learn digits (bundled) |
| `resting_regimes.ipynb` | Is there a regime that is stable, with sparse Kenyon cells (5–10%) and clean probes? | fails — no point in the 294-point grid satisfies everything; the nearest miss is stable and sparse but has no feeding response | — (follows `smell.ipynb` #64 and `sugar_feeding.ipynb` #65) | 135.0 min total (Apple M4 CPU, 10 numba threads) | brain data + raw annotations (downloaded automatically) |
| `robustness.ipynb` | Do five headline results (sugar → MN9, JO-CE → aBN1, LC4/LPLC2 → DNp01, APL sparseness, E-PG bump) hold with `tonic` and `gain` at ×0.8–×1.2 of the defaults? | partly — JO-CE → aBN1, LC4/LPLC2 → DNp01 and APL ×16 odors vs null pass their own rule at 25 of 25 points, though APL's odor code is sparse only at tonic ≥ ×1.0 and DNp01's blank fires in 84–100% of flies at tonic ×1.2; sugar → MN9 holds at 20 of 25 and the E-PG bump forms at 21 of 25, both failing where low tonic and low gain quiet the brain; none holds only at the defaults | — (re-tests `sugar_feeding`, `antennal_grooming`, `escape_response`, `apl_sparseness`, `heading_bump`) | 50.5 min total (Apple M4 CPU, idle; 2 worker processes × 1 numba thread) | brain data + raw annotations (downloaded automatically) |
| `smell.ipynb` | Does the smell pathway (ORNs → Kenyon cells → MBONs) produce a sparse Kenyon-cell code? | fails — Kenyon cells sit at 99.06% ± 2.44 active per step at rest (blank mean ± sd); across odors and strengths the range is 99.06–99.25%; odor–odor overlap is Jaccard 1.0000 at every strength | Honegger et al. 2011, *Cell*; Turner et al. 2008, *J. Neurophysiol.* | no total printed (360 odor runs 1.5 min; CPU) | brain data only |
| `sugar_bitter.ipynb` | Does bitter suppress the sugar → MN9 response (Shiu et al. 2024, Fig. 3a)? | partly — with `sensory_input=False`, bitter suppresses the sugar-evoked MN9 response in a graded way (83% at 200 Hz bitter, 5 ms steps); with flybrain's defaults it fails, because sugar does not raise MN9 there in the first place | Shiu et al. 2024, Fig. 3a | 11.9 min total (CPU, macOS arm, 8 numba threads) | brain data + raw annotations (downloaded automatically) |
| `sugar_feeding.ipynb` | Does the sugar → MN9 response of Shiu et al. reproduce on MaleCNS? | partly — with flybrain's defaults sugar leaves MN9 at ~2 Hz (50 Hz: −0.05 ± 0.20); with `sensory_input=False` it rises in a graded way (+1.00 at 20 Hz to +2.00 at 50 Hz) | Shiu et al. 2024 | 14.6 min total (CPU, macOS arm64, 10 numba threads) | brain data + raw annotations (downloaded automatically) |
| `taste_dopamine.ipynb` | Does sugar reach the reward dopamine neurons (PAM), and bitter PPL1? | partly — in the model as is 20 of 23 PAM/PPL1 types sit at the 50 Hz ceiling, so taste moves none (largest change 0.10 Hz); with APL's output ×16, bitter raises PPL1-γ1pedc +0.50 / +0.45 Hz and PPL1-γ1 +0.82 / +0.88 Hz (Holm-significant, gone on a scrambled wiring), while sugar reaches no PAM type (PAM-β'2 and -γ4/γ5 within 0.13 Hz) | Liu et al. 2012; Burke et al. 2012; Das et al. 2014 | 8.0 min total (CPU, macOS arm, 8 numba threads) | brain data + raw annotations (downloaded automatically) |
| `vision.ipynb` | Does the eye route carry visual signals through the optic lobe to the descending neurons? | partly — the `Eyes` route stops in the optic lobe (no descending neuron responds beyond ±0.2 spikes); the `FeatureDetectors` route reaches them side-specifically (loom drives DNp01 L +9.8 spikes; targets drive DNa02 on their side) | — (no single paper; `flybrain/eyes.py` model) | not printed; saved CPU run, 5 seeds | brain data only |
| `walking_inputs.ipynb` | What drives the walking descending neurons (MDN, DNa01, DNa02, DNg13)? | not demonstrated — characterisation, no paper claim tested; 51 of 352 candidate→DN pairs gave a called response vs 0 of 352 controls; direct excitatory inputs drive their target by +1 to +5 Hz | Bidaye et al. 2014 (MDN); Rayshubskiy et al. 2025 (DNa01/DNa02); Yang et al. 2024 (DNg13) | 89 conditions in 441 s (CPU) | brain data only |

## Notes

* Runtimes are the saved runs' printed totals, on the machine that ran them
  (Apple Silicon CPU unless the row says CUDA). Two notebooks (`quickstart`,
  `reservoir`) were run on CUDA; the rest on CPU. Runtimes will differ on other
  machines — `vision.ipynb` notes its numbers "may shift slightly on a machine
  with a different thread count".
* `tests/test_notebook_index.py` fails when a notebook in `notebooks/` is
  missing from this table, or when the table names a notebook that does not
  exist. Run it with `python -m pytest tests/test_notebook_index.py -q`.
