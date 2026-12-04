"""Expand gold matrix rows into ~100 labeled cases with jittered scores."""

from __future__ import annotations

import csv
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GOLD = ROOT / "data" / "evaluation" / "expected_cases.csv"
OUT = ROOT / "data" / "evaluation" / "labeled_cases.csv"
TARGET_ROWS = 100
JITTER = 0.04
SEED = 20251204


def _clamp(value: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, value))


def main() -> int:
    if not GOLD.is_file():
        print(f"Missing gold file: {GOLD}", file=sys.stderr)
        return 1

    with GOLD.open(newline="", encoding="utf-8") as handle:
        gold_rows = list(csv.DictReader(handle))

    rng = random.Random(SEED)
    expanded: list[dict[str, str]] = []
    variant = 0
    while len(expanded) < TARGET_ROWS:
        for row in gold_rows:
            if len(expanded) >= TARGET_ROWS:
                break
            variant += 1
            match = _clamp(float(row["catalog_match_score"]) + rng.uniform(-JITTER, JITTER))
            damage = _clamp(float(row["damage_score"]) + rng.uniform(-JITTER, JITTER))
            expanded.append(
                {
                    "row_id": f"L{variant:03d}",
                    "source_case_id": row["case_id"],
                    "product_id": row["product_id"],
                    "seller_id": row["seller_id"],
                    "customer_reason": row["customer_reason"],
                    "evidence_image": row["evidence_image"],
                    "catalog_match_score": f"{match:.4f}",
                    "damage_score": f"{damage:.4f}",
                    "policy_eligible": row["policy_eligible"],
                    "expected_resolution": row["expected_resolution"],
                    "expected_rule_id": row["expected_rule_id"],
                    "scenario_family": row["scenario_family"],
                    "jitter_seed": str(SEED),
                }
            )

    OUT.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = list(expanded[0].keys())
    with OUT.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(expanded)

    print(f"Wrote {len(expanded)} rows to {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())