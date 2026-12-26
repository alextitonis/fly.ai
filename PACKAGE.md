# flybrain

The complete central nervous system of an adult male fruit fly, *Drosophila melanogaster*, as a
spiking network you can run on your own computer: **166,700 neurons and 25.6 million
connections** from the [MaleCNS v1.0 connectome](https://male-cns.janelia.org), wired as
electron microscopy found them.

Nothing inside the brain is trained. You drive some of the fly's own neurons, step the network
forward, and read out what its descending neurons (the brain's commands to the body) do.

```sh
pip install flybrain              # CPU (numba)
pip install "flybrain[gpu]"       # plus CuPy for an NVIDIA GPU (CUDA 12)
```

```python
from flybrain import FlyBrain

brain = FlyBrain(device="auto")          # first run downloads the brain files (~260 MB) to ~/fly-data
left_loom = brain.cells(["LC4", "LPLC2"], side="L")   # looming detectors, left eye
giant_fiber = brain.cells(["DNp01"], side="L")        # the escape command neuron

for step in range(50):                   # one second at 20 ms per step
    fired = brain.step(inject=[(left_loom, 0.8)])
    if set(giant_fiber) & set(fired):
        print(f"left giant fiber fired at {step * brain.dt:.2f} s")
```

## What's new in 0.2.0

* `FlyBrain(..., deterministic=True)`: the same spikes on any machine and at any thread count (below).
* Brain downloads: a corrupt file is replaced instead of kept, existing files are kept with a warning when they
  come from another release, and two processes downloading at once no longer clash.
* `flybrain.sleep`: a day with no examples is skipped instead of crashing, small holdouts can't hide a recent
  regression, and `experts=True` handles multi-output predictions and empty batches.
* Fixes in the reservoir AUC (tied scores get their average rank), the eyes' threat channel (respects the encoder
  cap) and the web export (empty and uniform weight matrices).
* A reservoir benchmark against shuffled, rewired and random networks (results below).

Most of these fixes came from outside contributors. Thank you.

## What's in it

* `FlyBrain`: leaky integrate-and-fire over the whole connectome. `device="cpu" | "cuda" | "auto"`,
  `batch=8` runs 8 independent flies at once, plus `dt`, `sensory_input` and `refractory` options.
  `brain.cells([...])` finds neurons by cell type or superclass (`"descending_neuron"`).
* `Trace`, `run`, `Readout`: reservoir computing. Collect a spike trace of any neuron population
  over your task, then fit a cross-validated linear or logistic PCA readout to your labels.
* `Eyes`, `FeatureDetectors`: a visual encoder that drives the fly's visual projection neurons.
* `Sleeper`, `RidgeHeads` (`flybrain.sleep`): continual learning without forgetting, for any model. `wake()` keeps
  the day's examples; `sleep()` adds new parameters on top of the old ones, rehearses a small memory that keeps every
  context (season, task) in the mix, and refuses a night that would forget. `experts=True` keeps one model per
  context. `sleep_example.py` in the repo: a connectome fly learns which smells mean food as the seasons change.
* `flybrain.stats`: the statistics the notebooks share (see below).

## Statistics

`flybrain.stats` uses NumPy only.

| helper | use it for |
|---|---|
| `paired_runs(brain, stim, blank, seeds, steps, settle_s=3.0)` | running a stimulus and its matched blank: per-seed rates for both, plus whether each seed settled |
| `sign_flip(deltas)` | testing a paired difference (stimulus − blank, one value per seed): mean, SD, two-sided p, smallest reachable p |
| `holm(p)`, `bh(p)` | correcting every test in a notebook's family; NaN entries are not tests and are skipped |
| `wilson(k, n)` | a 95% interval for a proportion such as "fired in k of n flies" |
| `settled(first, last, mean)` | the settled rule: \|last third − first third\| ≤ max(0.25 Hz, 20% of the mean) |

* **Pairing.** Every condition has a matched blank: same brain, same seed, same settle, same length, no stimulus.
  `paired_runs` does `reset(seed)`, settles for 3 s, copies that state, then runs the stimulus and (from the copy)
  the blank. They share every noise draw, so an empty stimulus gives exactly the blank's rates. The unit of
  replication is the seed: the `batch=` flies of a seed are averaged first. The brain is left as it was found.
* **Corrections.** Holm across the whole family of tests a notebook reports is the primary correction; BH is the
  secondary one, reported next to it. Declare the family before looking at results.
* **Smallest reachable p.** Exact sign-flip enumerates 2^n sign patterns, so with n seeds p can't go below
  2/2^n: 0.25 at n = 3, 0.0078 at 8, 3.1e-5 at 16. Zero differences don't count towards n. Report this
  minimum with the result. If it can't clear Holm for your family size, use more seeds. Above 16 nonzero
  differences the test draws random sign patterns (99,999 by default, seeded). Then p = (k + 1)/(n_perm + 1),
  and the smallest p is 1e-5.

## Notebooks

The `notebooks/` folder holds one notebook per question the model was asked,
from the quickstart demo to the heading-bump and reservoir experiments. [`notebooks/README.md`](https://github.com/alextitonis/fly.ai/blob/main/notebooks/README.md) indexes every notebook: the question
it asks, the verdict in one line, the paper it compares with, its runtime, and
what it needs to run. `tests/test_notebook_index.py` fails if a notebook is
missing from that index, or if the index names a notebook that does not exist.

## Data

The brain files live in `$FLY_DATA` (default `~/fly-data`). The first `FlyBrain()` downloads them;
you can also run it ahead of time:

```sh
flybrain download                 # prebuilt files, sha256-checked
flybrain build                    # or build them from the MaleCNS release (~1.1 GB; pip install "flybrain[build]")
flybrain info                     # data folder and GPU status
```

The first step on CPU is slow while numba compiles (about 1.5 s); later steps take about 10–15 ms
on 24 threads. On an RTX 4060 laptop GPU a step takes about 2 ms.

## Benchmarks

`python scripts/bench_flybrain.py` (in the repository) measures your machine and prints a row for
this table. *Low* load is the brain at rest (noise only, ~11,400 spikes per step); *high* load
injects +1.5 V into a fixed random 10% of neurons every step (~35,400 spikes per step). Batch
columns are ms per step for that many flies at low load. Medians over 50 steps (fewer for big CPU
batches); load time is with the brain files already downloaded and in the OS file cache.

| hardware | device | threads | load (s) | first step (s) | ms/step low | ms/step high | batch 1 | batch 8 | batch 32 | peak memory | versions |
|---|---|---|---|---|---|---|---|---|---|---|---|
| AMD Ryzen AI 9 HX 370, Windows 11 | cpu | 24 | 0.4 | 1.43 | 10.4 | 13.1 | 9.3 | 112 | 344 | 774 MB RAM | numpy 2.2.6, numba 0.66.0 |
| same laptop: RTX 4060 Laptop GPU | cuda | - | 1.0 | 0.21 | 1.97 | 1.91 | 1.70 | 14.4 | 87.0 | 361 MB GPU pool | cupy 14.2.0 |
| GitHub Actions, AMD EPYC 9V74 | cpu | 4 | 0.4 | 1.78 | 5.96 | 12.33 | 5.76 | 23.89 | 73.08 | 697 MB RAM | numpy 2.5.5, numba 0.68.1 |
| same, `deterministic=True` | cpu | 4 | 0.4 | 1.27 | 34.23 | 49.26 | 33.94 | 282.00 | 951.43 | 896 MB RAM | numpy 2.5.5, numba 0.68.1 |

Batching runs flies side by side but does not make them cheaper here: per fly, a batch of 8 or 32
costs 1.2–1.5× one fly on CPU and 1.1–1.6× one fly on this GPU. Measured with flybrain
0.1.0 on Python 3.13. Rows from other machines are welcome.

### Same spikes at any thread count

The default CPU path splits the spikes across `numba.get_num_threads()` and scatters their weights
into one accumulator, so the float32 sum order depends on the core count: the same seed gives
different spikes on different machines. `FlyBrain(..., deterministic=True)` sums each neuron's input
row by row on the canonical CSR instead. One accumulator per postsynaptic neuron, its incoming edges
visited in the matrix's own ascending order, so the order is a property of the connectome and every
thread count gives the same bits.

It is also the order the default path already uses at one thread, so opting in reproduces an
existing 1-thread trace exactly rather than drifting from it. On an order-sensitive graph
(`float32` magnitudes of `1e8` and `1e-8`) the default kernel disagrees with its own 1-thread result
in 41 of 400 entries at 2 threads and 34 at 4; the deterministic kernel agrees in all 400 at both.
On the real brain, 100 steps at seed 64, the deterministic path's spikes at one thread are identical
to the default path's.

The cost is one pass over every edge per step rather than only the fired neurons' edges, which is
what the GPU path already pays. It shows in the last row of the table: about 5x at batch 1 and up to
13x at batch 32, where the sparse scatter's advantage is largest. That is the price of bit-exact
reproduction, and it is why the flag is off by default. A fixed-bucket reduction would cost 1.5-3x
instead, at the price of no longer matching an existing 1-thread run.

The flag applies to the CPU path. A CUDA device already computes the same row-wise product, so the
flag changes nothing there and is accepted so the same code runs on either device.

### Is the real wiring a better reservoir than random networks?

`python scripts/bench_reservoir.py` runs two tasks — the 8×8 digit classification with the
encoding of `notebooks/reservoir.ipynb`, and blob-position classification through `flybrain.eyes`
— on the connectome and on three controls built from it: the same weights shuffled between
neuron pairs, a degree-preserving rewiring, and an Erdős–Rényi graph. All three controls have
exactly the connectome's 25,088,107 connections and no duplicate pairs. The loaded connectome
has 65 self-loops; weight-shuffle keeps those pairs, so it has the same 65. Rewiring rejects a
self-loop when it redraws a collision (every neuron's in-degree is unchanged), and Erdős–Rényi
never draws one, so those two have none. Erdős–Rényi postsynaptic targets are drawn only among
the rows the loaded connectome itself delivers input to. The script prints nnz and the self-loop
count on every seed. Every control is strength-matched (every neuron's total input strength as
in the connectome). The same input neurons, readout population, trace settings and seeds are
used for every network. Readouts are `flybrain.reservoir`'s.

The eye-position candidates are the three steps already probed for this slot: step 7 (last
step the blob is on), step 10 (two steps after it turns off), and step 11 (last step of the
12-step slot). Seeds 5, 6 and 7, not the reported seeds, pick the one with the largest range
of the four networks' mean accuracies, so the reported step is where those networks disagreed
most on the selection seeds. An exact tie takes the earlier step. This run's separations were
0.1926, 0.4370 and 0.1185, so step 10 was frozen, and seeds 0–4 were scored only there. Each
of those readouts is also scored with its training labels permuted.

**The results below are out of date and have not been rerun yet.** The weight-shuffle and Erdős–Rényi
controls shuffled signed weights, which gave almost every neuron both excitatory and inhibitory outputs (the
connectome has no such neuron); since #1446 they keep each neuron's sign. And every network's readout was
tuned on folds that held out whole classes; since #1482 the folds mix classes. All four columns may change.

| task | connectome | weight-shuffle | rewired | Erdős–Rényi | winner |
|---|---|---|---|---|---|
| digits (600) | 0.497 ± 0.038 | 0.348 ± 0.034 | 0.329 ± 0.023 | 0.548 ± 0.025 | none robust (ER ahead 4/5, p ≈ 0.13) |
| eye position (L/C/R) | 0.347 ± 0.115 (at chance; beats shuffled-label baseline on 1/5 seeds) | 0.453 ± 0.054 | 0.347 ± 0.051 | 0.578 ± 0.057 | Erdős–Rényi |

Mean ± sample sd over seeds 0–4. On digits the connectome beats weight-shuffle on 5/5 seeds
(+0.111, +0.137, +0.183, +0.209, +0.105; paired t=7.31, two-sided p=0.002) and beats rewired
on 5/5 (+0.118, +0.170, +0.176, +0.190, +0.183; paired t=13.03, two-sided p=0.000 at three
decimals). Erdős–Rényi is the only control ahead of the connectome, on 4/5 seeds, by +0.137,
+0.033, -0.013, +0.013, +0.085 (paired t=1.90, two-sided p=0.131). That margin is not robust,
so the winner cell reads none robust (ER ahead 4/5, p ≈ 0.13). The cell's p ≈ 0.13 is that
printed p=0.131. Weight-shuffle keeps the pairs and scrambles the weights, and it falls from
0.497 to 0.348, so on digits the weight arrangement on the real pairs matters.

On eye position there are 45 test samples. Analytic 3-class chance is 0.333, se 0.070. The
connectome and the rewired network both score 0.347, inside that band. The shuffled-label
baseline scored connectome 0.373 ± 0.067, weight-shuffle 0.302 ± 0.095, rewired 0.289 ± 0.016
and Erdős–Rényi 0.373 ± 0.102. The connectome scores at chance on eye position. It beats its
shuffled-label baseline on only 1/5 seeds (seed 2: 0.533 vs 0.333; the other four are lower:
0.244 vs 0.289, 0.289 vs 0.378, 0.378 vs 0.467, 0.289 vs 0.400). Erdős–Rényi beats the
connectome on 5/5 seeds (+0.333, +0.244, +0.111, +0.244, +0.222; paired t=6.50, two-sided
p=0.003).

Measured with flybrain 0.1.1, Python 3.12.4, scikit-learn 1.9.1, numpy 2.5.5, scipy 1.18.1 and
numba 0.68.1 on a 12-thread Apple-Silicon CPU. One run of this revision took 33 min 47 s
(real 2026.62 s).

## Built with flybrain

* [flyplays](https://pypi.org/project/flyplays/): the same brain plays Flappy Bird, Doom and any web game, with
  nothing trained.
* [Poke a fly brain](https://huggingface.co/spaces/alextoti1/poke-a-fly-brain): the full connectome in your browser.
  Stimulate neurons and watch the spikes spread.
* [Connectome screen](https://huggingface.co/datasets/alextoti1/connectome-screen): a dataset of what each part of
  the brain does when driven.
* [fly.ai](https://flyaiworld.com): trading agents whose decisions come from this brain.

Built something with it? Open an issue on GitHub and we'll add it here.

## Credits and license

Code: MIT. The connectome data is MaleCNS v1.0 by FlyEM (HHMI Janelia), the University of
Cambridge, the MRC Laboratory of Molecular Biology and Google Research, used under
[CC BY 4.0](https://male-cns.janelia.org/download/). If you use it, cite Berg, S. et al. (2026),
*Sexual dimorphism in the complete connectome of the Drosophila male central nervous system*, *Cell*.
The neuron model follows [Fly64](https://github.com/ornata/fly) by Jessica Paquette.

Source, experiments and results: [github.com/alextitonis/fly.ai](https://github.com/alextitonis/fly.ai)
