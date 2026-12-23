---
title: Poke a fruit-fly brain
emoji: 🪰
colorFrom: green
colorTo: gray
sdk: static
app_file: index.html
pinned: false
license: mit
short_description: The full fruit-fly connectome, live in your browser
tags:
  - neuroscience
  - connectome
  - drosophila
  - spiking-neural-network
  - computational-neuroscience
---

# Poke a fruit-fly brain

The complete male fruit-fly central nervous system (MaleCNS v1.0: 166,700 neurons, 25.6 million connections) runs
live in your browser as leaky integrate-and-fire neurons, wired as electron microscopy mapped them. Nothing is trained.

Touch an antenna and the grooming interneuron aBN1 on that side fires (Shiu et al., *Nature* 2024). Cast a looming
shadow and the giant fiber, the escape neuron, fires. Two buttons re-run the repository's notebook protocols on the brain
in your tab, so you can check the numbers yourself.

- Model and data: the Python package [`flybrain`](https://pypi.org/project/flybrain/) (`pip install flybrain`).
- Notebooks with full measurements and limits: [github.com/alextitonis/fly.ai/notebooks](https://github.com/alextitonis/fly.ai/tree/main/notebooks).
- Screening dataset: [alextoti1/connectome-screen](https://huggingface.co/datasets/alextoti1/connectome-screen).

Connectome: [MaleCNS v1.0](https://male-cns.janelia.org) by FlyEM (HHMI Janelia) and collaborators, CC BY 4.0. The
`connectome/` files are a compressed export of it (`python -m flybrain export --web connectome --sensory-input`).

Page source: `world/lab.html` and `world/src/lab/` in the fly.ai repository.
