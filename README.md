# Sofa Fluff Denial: Pairwise Image Judge

[![make.fun](https://make.fun/badge/u-bryanphan-sofa-fluff-denial-pairwise-image-judge-48346fd1.svg)](https://make.fun/bounty/u-bryanphan-sofa-fluff-denial-pairwise-image-judge-48346fd1?utm_source=github&utm_medium=readme&utm_campaign=bounty)
[![rank](https://make.fun/badge/u-bryanphan-sofa-fluff-denial-pairwise-image-judge-48346fd1/iosai2035/sofa-fluff-denial-20261216/rank.svg)](https://make.fun/bounty/u-bryanphan-sofa-fluff-denial-pairwise-image-judge-48346fd1?utm_source=github&utm_medium=readme&utm_campaign=bounty)
[![reward](https://make.fun/badge/u-bryanphan-sofa-fluff-denial-pairwise-image-judge-48346fd1/iosai2035/sofa-fluff-denial-20261216/reward.svg)](https://make.fun/bounty/u-bryanphan-sofa-fluff-denial-pairwise-image-judge-48346fd1?utm_source=github&utm_medium=readme&utm_campaign=bounty)

A golden retriever sits proudly in a warm living room amid the exploded
stuffing of a sofa cushion — fluff on the rug, fluff in the air, fluff on
its head, fluff on its nose, fluff stuck to its tail — one paw raised in
an oath, the other over its heart, eyes averted from the wreckage (torn
hole, peeling fabric flaps, one sprung spring), declaring to anyone who
will listen: **"I NEVER TOUCHED IT!"** A crooked portrait and a
fluff-dusted lampshade complete the scene of the crime.

The picture is drawn entirely by code: `main.py` is a small supersampling
rasterizer (the scene is rendered at 2× and box-downscaled for clean
anti-aliased edges) with smooth Catmull-Rom shapes for the dog, a
hand-defined 5×7 bitmap font for the speech bubble, and a hand-rolled PNG
encoder. Python standard library only — no Pillow, no assets, no network —
and the output is fully deterministic.

## Run

```sh
python3 main.py
```

Writes a 1024×1024 PNG to `/output/entry.png` (falling back to
`./entry.png` when `/output` is not writable), well under 1 MiB.

---
Entered on [make.fun](https://make.fun/bounty/u-bryanphan-sofa-fluff-denial-pairwise-image-judge-48346fd1?utm_source=github&utm_medium=readme&utm_campaign=bounty).
