"""Measure p50/p95 scoring latency on local hardware after warm model load."""

from __future__ import annotations

import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import get_settings
from app.scoring import catalog_match_score, damage_likelihood, embed_image, load_model


def percentile(sorted_vals: list[float], p: float) -> float:
    if not sorted_vals:
        return 0.0
    k = (len(sorted_vals) - 1) * p
    f = int(k)
    c = min(f + 1, len(sorted_vals) - 1)
    if f == c:
        return sorted_vals[f]
    return sorted_vals[f] + (sorted_vals[c] - sorted_vals[f]) * (k - f)


def main() -> None:
    settings = get_settings()
    image = settings.catalog_dir / "KRT-204.jpg"
    if not image.exists():
        raise SystemExit("Run generate_placeholders.py first")

    print("Loading model (cold)…")
    t0 = time.perf_counter()
    load_model()
    cold = time.perf_counter() - t0
    print(f"Cold load: {cold:.2f}s")

    ref = embed_image(image)
    samples: list[float] = []
    n = 8
    for i in range(n):
        t1 = time.perf_counter()
        _ = catalog_match_score(image, ref)
        _ = damage_likelihood(image)
        elapsed = time.perf_counter() - t1
        samples.append(elapsed)
        print(f"  run {i + 1}/{n}: {elapsed:.3f}s")

    samples_sorted = sorted(samples)
    p50 = percentile(samples_sorted, 0.50)
    p95 = percentile(samples_sorted, 0.95)
    mean = statistics.mean(samples)

    out_dir = Path(__file__).resolve().parents[2] / "docs"
    out_dir.mkdir(parents=True, exist_ok=True)
    report = out_dir / "latency.md"
    report.write_text(
        "\n".join(
            [
                "# Measured local latency",
                "",
                "- Device: CPU (open_clip ViT-B-32 / laion2b_s34b_b79k)",
                f"- Cold model load: **{cold:.2f}s**",
                f"- Warm catalog+damage scoring (n={n}):",
                f"  - mean: **{mean:.3f}s**",
                f"  - p50: **{p50:.3f}s**",
                f"  - p95: **{p95:.3f}s**",
                "",
                "Numbers are machine-specific. Re-run `python scripts/measure_latency.py`.",
                "",
            ]
        ),
        encoding="utf-8",
    )
    print(f"Wrote {report}")
    print(f"p50={p50:.3f}s p95={p95:.3f}s mean={mean:.3f}s")


if __name__ == "__main__":
    main()
