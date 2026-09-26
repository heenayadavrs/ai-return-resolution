"""Seed 10–15 demo return cases covering the acceptance matrix (mocked scores path).

Uses the decision engine directly so demo cases land with correct verdicts even when
placeholder images produce unreliable CLIP scores. Real image scoring still runs via API.
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import get_settings, load_thresholds
from app.db import SessionLocal, init_db
from app.decision import decide
from app.models import AuditEvent, CustomerReason, ReturnCase, Verdict

# (order_id, sku, reason, evidence_filename, similarity, damage)
CASES = [
    ("ORD-10001", "KRT-204", CustomerReason.not_liked, "KRT-204_match_clean.jpg", 0.91, 0.12),
    ("ORD-10002", "SHOE-118", CustomerReason.doesnt_fit, "SHOE-118_match_clean.jpg", 0.88, 0.10),
    ("ORD-10003", "KRT-204", CustomerReason.defective, "KRT-204_match_damaged.jpg", 0.91, 0.78),
    ("ORD-10004", "KRT-204", CustomerReason.wrong_item, "KRT-204_mismatch.jpg", 0.32, 0.20),
    ("ORD-10005", "MUG-045", CustomerReason.wrong_item, "MUG-045_match_clean.jpg", 0.90, 0.15),
    ("ORD-10006", "BAG-331", CustomerReason.defective, "BAG-331_match_clean.jpg", 0.89, 0.22),
    ("ORD-10007", "WATCH-077", CustomerReason.not_liked, "KRT-204_mismatch.jpg", 0.28, 0.18),
    ("ORD-10008", "LAMP-012", CustomerReason.doesnt_fit, "KRT-204_mismatch.jpg", 0.25, 0.14),
    ("ORD-10009", "BOTTLE-501", CustomerReason.not_liked, "BOTTLE-501_match_damaged.jpg", 0.87, 0.72),
    ("ORD-10010", "HEADPH-209", CustomerReason.defective, "KRT-204_mismatch.jpg", 0.30, 0.80),
    ("ORD-10011", "MUG-045", CustomerReason.defective, "MUG-045_match_damaged.jpg", 0.86, 0.74),
    ("ORD-10012", "BAG-331", CustomerReason.wrong_item, "KRT-204_mismatch.jpg", 0.35, 0.18),
]


def main() -> None:
    settings = get_settings()
    thresholds = load_thresholds()
    init_db()

    with SessionLocal() as db:
        # Clear previous demo seed for idempotent re-runs.
        db.query(AuditEvent).delete()
        db.query(ReturnCase).delete()
        db.commit()

        for order_id, sku, reason, evidence_name, sim, dmg in CASES:
            src = settings.evidence_dir / evidence_name
            if not src.exists():
                raise SystemExit(f"Missing evidence image: {src}")
            dest = settings.evidence_dir / f"seed_{order_id}_{evidence_name}"
            shutil.copy2(src, dest)

            decision = decide(
                reason=reason,
                similarity=sim,
                damage=dmg,
                policy_eligible=True,
                match_threshold=float(thresholds["match_threshold"]),
                damage_threshold=float(thresholds["damage_threshold"]),
            )
            row = ReturnCase(
                order_id=order_id,
                sku=sku,
                customer_reason=reason,
                image_path=str(dest),
                policy_eligible=True,
                similarity_score=sim,
                damage_score=dmg,
                verdict=decision.verdict,
                rule_id=decision.rule_id,
                explanation=decision.explanation,
            )
            db.add(row)
            db.flush()
            db.add(
                AuditEvent(
                    return_id=row.id,
                    event_type="seed",
                    payload={
                        "verdict": decision.verdict.value,
                        "rule_id": decision.rule_id,
                        "seeded": True,
                    },
                )
            )
        db.commit()
        print(f"Seeded {len(CASES)} demo return cases.")
        for v in Verdict:
            n = db.query(ReturnCase).filter(ReturnCase.verdict == v).count()
            print(f"  {v.value}: {n}")


if __name__ == "__main__":
    main()
