# Measured local latency

- Device: CPU (open_clip ViT-B-32 / laion2b_s34b_b79k)
- Cold model load (or noop if already warm in-process): **30.14s**
- Warm catalog+damage scoring (n=5):
  - mean: **0.770s**
  - p50: **0.387s**
  - p95: **2.335s**

Numbers are machine-specific. Re-run `python scripts/measure_latency.py`.
