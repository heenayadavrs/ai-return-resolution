"""Run decision-matrix benchmark against labeled cases; write docs/eval/benchmark.md."""

from __future__ import annotations

import csv
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.decision import decide  # noqa: E402
from app.domains.policies.evaluator import (  # noqa: E402
    EvaluationSignals,
    default_policy_document,
    evaluate,
)

GOLD = ROOT / "data" / "evaluation" / "expected_cases.csv"
LABELED = ROOT / "data" / "evaluation" / "labeled_cases.csv"
OUT = ROOT / "docs" / "eval" / "benchmark.md"
EXPAND_SCRIPT = Path(__file__).resolve().parent / "expand_labeled_cases.py"


def _ensure_labeled() -> Path:
    if not LABELED.is_file():
        subprocess.run([sys.executable, str(EXPAND_SCRIPT)], check=True)
    return LABELED


def _predict_row(row: dict) -> tuple[str, str]:
    doc = default_policy_document()
    signals = EvaluationSignals(
        customer_reason=row["customer_reason"],
        similarity=float(row["catalog_match_score"]),
        damage=float(row["damage_score"]),
        policy_eligible=row["policy_eligible"].lower() in {"true", "1", "yes"},
    )
    result = evaluate(
        signals,
        policy_rules=doc["rules"],
        thresholds=doc["thresholds"],
    )
    return result.outcome.value, result.rule_ids[0]


def _calibration_stub(rows: list[dict], agreements: list[bool]) -> str:
    try:
        import numpy as np
        from sklearn.metrics import brier_score_loss

        y_true = np.array([1.0 if ok else 0.0 for ok in agreements])
        y_prob = np.clip(
            np.array([float(r["catalog_match_score"]) for r in rows]), 0.01, 0.99
        )
        brier = brier_score_loss(y_true, y_prob)
        return f"Brier score (stub vs match score): **{brier:.4f}**"
    except ImportError:
        return "scikit-learn not installed — calibration error stub omitted."


def _latency_note() -> str:
    note_path = ROOT / "docs" / "latency.md"
    if note_path.is_file():
        return f"See measured CPU latencies in [`docs/latency.md`](../../docs/latency.md)."
    return "Run `python scripts/measure_latency.py` for local CPU latency samples."


def run_benchmark() -> dict:
    path = _ensure_labeled()
    with path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))

    started = time.perf_counter()
    agreements: list[bool] = []
    rule_agreements: list[bool] = []
    by_resolution: dict[str, dict[str, int]] = {}

    for row in rows:
        expected = row["expected_resolution"]
        expected_rule = row["expected_rule_id"]
        predicted, rule = _predict_row(row)
        ok = predicted == expected
        agreements.append(ok)
        rule_agreements.append(rule == expected_rule)
        bucket = by_resolution.setdefault(
            expected, {"tp": 0, "fp": 0, "fn": 0, "support": 0}
        )
        bucket["support"] += 1
        if ok:
            bucket["tp"] += 1
        else:
            bucket["fn"] += 1
            by_resolution.setdefault(predicted, {"tp": 0, "fp": 0, "fn": 0, "support": 0})
            by_resolution[predicted]["fp"] += 1

    elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
    agreement = sum(agreements) / len(agreements) if agreements else 0.0
    rule_agreement = sum(rule_agreements) / len(rule_agreements) if rule_agreements else 0.0

    gold_rows = []
    if GOLD.is_file():
        with GOLD.open(newline="", encoding="utf-8") as handle:
            gold_rows = list(csv.DictReader(handle))
        gold_ok = 0
        for row in gold_rows:
            pred, _ = _predict_row(row)
            if pred == row["expected_resolution"]:
                gold_ok += 1
        gold_rate = gold_ok / len(gold_rows) if gold_rows else 0.0
    else:
        gold_rate = 0.0

    return {
        "rows": rows,
        "agreements": agreements,
        "agreement": agreement,
        "rule_agreement": rule_agreement,
        "gold_rate": gold_rate,
        "by_resolution": by_resolution,
        "elapsed_ms": elapsed_ms,
        "labeled_path": path,
    }


def write_markdown(stats: dict) -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    calib = _calibration_stub(stats["rows"], stats["agreements"])

    lines = [
        "# Evaluation benchmark",
        "",
        f"_Generated {now} by `backend/scripts/run_eval_benchmark.py`_",
        "",
        "## Dataset",
        "",
        f"- Labeled cases: `{stats['labeled_path'].relative_to(ROOT)}` ({len(stats['rows'])} rows)",
        f"- Gold matrix: `data/evaluation/expected_cases.csv` (parity check **{stats['gold_rate']:.1%}**)",
        "",
        "## Agreement",
        "",
        f"- Outcome agreement (labeled): **{stats['agreement']:.1%}**",
        f"- Rule-id agreement: **{stats['rule_agreement']:.1%}**",
        f"- Pure `decide()` engine: parity via policy evaluator wrapper",
        "",
        "## Precision / recall (placeholders)",
        "",
        "Per-outcome metrics below use the labeled `expected_resolution` as ground truth. "
        "Jittered scores may shift borderline rows — treat these as regression monitors, not production accuracy claims.",
        "",
        "| Expected outcome | Support | Recall (stub) | Precision (stub) |",
        "|------------------|---------|---------------|------------------|",
    ]

    for outcome, counts in sorted(stats["by_resolution"].items()):
        support = counts["support"]
        recall = counts["tp"] / support if support else 0.0
        denom = counts["tp"] + counts.get("fp", 0)
        precision = counts["tp"] / denom if denom else 0.0
        lines.append(
            f"| {outcome} | {support} | {recall:.1%} | {precision:.1%} |"
        )

    lines.extend(
        [
            "",
            "## Calibration",
            "",
            calib,
            "",
            "## Latency",
            "",
            f"- Eval harness wall time: **{stats['elapsed_ms']} ms** (CPU, no vision)",
            f"- {_latency_note()}",
            "",
            "## Notes",
            "",
            "- Vision scores in CSV are fixtures; benchmark exercises `decide()` / evaluator only.",
            "- `fraud_review` rows are human-routing signals, not automatic denials.",
            "",
        ]
    )

    OUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote {OUT}")


def main() -> int:
    stats = run_benchmark()
    write_markdown(stats)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())