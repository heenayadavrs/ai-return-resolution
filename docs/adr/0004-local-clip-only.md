# ADR 0004: Local CLIP-family vision only (MVP)

## Status

Accepted

## Context

Return evidence scoring must run locally for portfolio demos without paid cloud vision APIs.

## Decision

- Default production path: `open_clip` ViT-B-32 checkpoint on CPU/GPU.
- `USE_FAKE_VISION=true` swaps `FakeVisionProvider` for CI, compose, and proof tests.
- Scores are calibrated for display but never exposed as legal truth.

## Consequences

- Poor lighting / occlusion → `needs_review`, not silent approval.
- Model limitations documented in README; latency measured via `scripts/measure_latency.py`.
- Future providers implement `VisionProvider` without changing `decide()`.