# Evaluation benchmark

_Generated 2026-12-04 14:56 UTC by `backend/scripts/run_eval_benchmark.py`_

## Dataset

- Labeled cases: `data\evaluation\labeled_cases.csv` (100 rows)
- Gold matrix: `data/evaluation/expected_cases.csv` (parity check **100.0%**)

## Agreement

- Outcome agreement (labeled): **100.0%**
- Rule-id agreement: **100.0%**
- Pure `decide()` engine: parity via policy evaluator wrapper

## Precision / recall (placeholders)

Per-outcome metrics below use the labeled `expected_resolution` as ground truth. Jittered scores may shift borderline rows — treat these as regression monitors, not production accuracy claims.

| Expected outcome | Support | Recall (stub) | Precision (stub) |
|------------------|---------|---------------|------------------|
| auto_approved | 18 | 100.0% | 100.0% |
| fraud_review | 24 | 100.0% | 100.0% |
| needs_review | 24 | 100.0% | 100.0% |
| seller_fault | 34 | 100.0% | 100.0% |

## Calibration

scikit-learn not installed — calibration error stub omitted.

## Latency

- Eval harness wall time: **1.16 ms** (CPU, no vision)
- See measured CPU latencies in [`docs/latency.md`](../../docs/latency.md).

## Notes

- Vision scores in CSV are fixtures; benchmark exercises `decide()` / evaluator only.
- `fraud_review` rows are human-routing signals, not automatic denials.
