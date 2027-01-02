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

## What's new in 0.3.0

New:

* `flybrain.stats`: paired runs with matched blanks, exact sign-flip tests, Holm and BH corrections (below).
* `flybrain.controls`: shuffled, rewired and random versions of the wiring to compare the real one against, each with
  a report of what it kept.
* `brain.refresh_csr()`: call it after changing the wiring of a `deterministic=True` or CUDA brain.

Results that can change:

* Readouts drop components that are only rounding noise. With fewer samples than components, these could make
  predictions wrong by a factor of millions. A readout also reports how many components it really kept.
* The eye input is rescaled when `dt` isn't 0.020, like `tonic` already was.
* `flybrain.sleep`: `r2` scores each output against its own mean, a new expert starts from the shared model, and small
  nights and every context are checked before a night is accepted.
* A neuron listed twice in `stimulate` or `inject` gets both amounts.

Fixes:

* `stimulate` and `inject` take an empty list, or one neuron with an amount per fly. Changing the returned spikes no
  longer affects the next step.
* `Trace` accepts boolean masks and repeated neurons, and `Readout.load` finds files saved without `.npz`.
* Filling the sleep memory is hundreds of times faster.
* The web export is the same byte for byte each time, and only deletes its own old files.
* An empty `FLY_DATA` counts as not set, and `flybrain build` recovers from interrupted downloads.
* The reservoir benchmark was corrected and rerun (below).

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
  context (season, task) in the mix, and refuses a night that forgets by more than `old_tol` on any
  context. `experts=True` keeps one model per context. `sleep_example.py` in the repo: a connectome fly learns which smells mean food as the seasons change.
* `flybrain.stats`: the statistics the notebooks share (see below).
* `flybrain.controls`: `weight_shuffle`, `degree_preserving` and `erdos_renyi` control wirings, matched to the real
  one's input strength.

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

Whether batching makes flies cheaper depends on the machine. On the 24-thread laptop above it
does not: per fly, a batch of 8 or 32 costs 1.2–1.5× one fly on CPU and 1.1–1.6× one fly on its
GPU. On the 4-thread GitHub Actions runner in the same table it does: a batch of 8 costs about
0.5× and a batch of 32 about 0.4× one fly per fly. Measured with flybrain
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
neuron pairs, a degree-preserving rewiring, and an Erdős–Rényi graph. The weight-shuffle and
Erdős–Rényi controls keep each neuron's sign, so none is both excitatory and inhibitory. All three controls have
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
0.1037, 0.0963 and 0.0963, so step 7 was frozen, and seeds 0–4 were scored only there. Each
of those readouts is also scored with its training labels permuted.

| task | connectome | weight-shuffle | rewired | Erdős–Rényi | winner |
|---|---|---|---|---|---|
| digits (600) | 0.527 ± 0.022 | 0.422 ± 0.051 | 0.359 ± 0.020 | 0.434 ± 0.031 | connectome (5/5 seeds against each control) |
| eye position (L/C/R) | 0.382 ± 0.088 | 0.307 ± 0.073 | 0.396 ± 0.110 | 0.356 ± 0.079 | none (all near chance, 0.333) |

The digits row was run with 26 injected ORN neurons among the 2,000 readout neurons, the same ones
for every network; the script now leaves out every ORN type (#1968) and the row has not been rerun
since.

Mean ± sample sd over seeds 0–4. On digits the connectome beats every control on 5/5 seeds:
weight-shuffle by +0.157, +0.039, +0.137, +0.059, +0.131 (paired t=4.49, two-sided p=0.011),
rewired by +0.163, +0.196, +0.144, +0.150, +0.183 (paired t=17.03, two-sided p<0.001) and
Erdős–Rényi by +0.085, +0.072, +0.059, +0.118, +0.131 (paired t=6.82, two-sided p=0.002).
Weight-shuffle keeps the pairs and scrambles the weights, and it scores 0.422 against 0.527, so
on digits the weight arrangement on the real pairs matters. This is one small task and five
seeds: it says the real wiring beats these three controls here, not that it is a better
reservoir in general.

On eye position there are 45 test samples. Analytic 3-class chance is 0.333, se 0.070, and all
four networks score within one se of it. The shuffled-label baseline scored connectome
0.342 ± 0.064, weight-shuffle 0.302 ± 0.075, rewired 0.369 ± 0.060 and Erdős–Rényi
0.329 ± 0.029. The connectome beats its own baseline on 2/5 seeds, ties on 2 and is lower on 1.
No control differs reliably from the connectome (weight-shuffle p=0.324, rewired p=0.837,
Erdős–Rényi p=0.284), so this task does not separate the networks. The script prints the highest
mean, rewired, as its winner.

Earlier versions of this table had Erdős–Rényi ahead on both tasks. Two things have been fixed
since: weight-shuffle and Erdős–Rényi used to shuffle signed weights, which gave almost every
neuron both excitatory and inhibitory outputs (#1446), and the readouts were tuned on folds that
held out whole classes (#1482). This run was also on a different computer, so the change cannot
be split between them.

Measured with flybrain 0.2.0 plus the fixes above (commit `812292a9`), Python 3.13.14,
scikit-learn 1.9.0, numpy 2.2.6, scipy 1.18.0 and numba 0.66.0 on an AMD Ryzen AI 9 HX 370, using
12 of its 24 threads at low priority. The run took 1 h 13 min.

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
