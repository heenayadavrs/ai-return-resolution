"""AI analysis orchestration for return cases."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any
from uuid import UUID

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import load_thresholds
from app.core.permissions import Role
from app.decision import Decision as EngineDecision
from app.decision import decide
from app.domains.ai.calibration import calibrate_scores
from app.domains.ai.circuit_breaker import CircuitBreaker, CircuitBreakerOpen
from app.domains.ai.provider import AnalysisResult, VisionProvider
from app.domains.ai.storage import download_to_temp
from app.domains.models import (
    AIAnalysis,
    Decision,
    DecisionOutcome,
    DecisionSource,
    Product,
    ReturnCase,
    ReturnCaseStatus,
)
from app.domains.returns import repository as repo
from app.domains.returns.transitions import apply_transition
from app.models import Verdict

logger = logging.getLogger(__name__)

_ANALYSIS_RULE_UNAVAILABLE = "analysis_unavailable"
_QUALITY_RULE = "IMAGE_QUALITY_INADEQUATE"


def _idempotency_key(case_id: UUID) -> str:
    return f"analyze:{case_id}"


def _case_state_snapshot(case: ReturnCase) -> dict[str, Any]:
    return {
        "status": case.status.value,
        "version": case.version,
        "analysis_unavailable": case.analysis_unavailable,
    }


def get_existing_analysis(
    session: Session, tenant_id: UUID, case_id: UUID
) -> AIAnalysis | None:
    key = _idempotency_key(case_id)
    return session.execute(
        select(AIAnalysis).where(
            AIAnalysis.tenant_id == tenant_id,
            AIAnalysis.idempotency_key == key,
        )
    ).scalar_one_or_none()


def _verdict_to_outcome(verdict: Verdict) -> DecisionOutcome:
    return DecisionOutcome(verdict.value)


def _evaluate_decision(
    *,
    reason: str,
    similarity: float,
    damage: float,
    policy_eligible: bool,
    quality_ok: bool,
    thresholds: dict[str, Any],
) -> EngineDecision:
    try:
        from app.domains.policies.evaluator import evaluate_case  # type: ignore
    except ImportError:
        evaluate_case = None

    if not quality_ok:
        return EngineDecision(
            verdict=Verdict.needs_review,
            explanation="Image quality is inadequate for automated visual assessment.",
            rule_id=_QUALITY_RULE,
        )

    match_threshold = float(thresholds.get("match_threshold", 0.75))
    damage_threshold = float(thresholds.get("damage_threshold", 0.60))

    if evaluate_case is not None:
        try:
            return evaluate_case(
                reason=reason,
                similarity=similarity,
                damage=damage,
                policy_eligible=policy_eligible,
                match_threshold=match_threshold,
                damage_threshold=damage_threshold,
            )
        except Exception as exc:
            logger.warning("Policy evaluator failed, using decide(): %s", exc)

    return decide(
        reason,
        similarity,
        damage,
        policy_eligible,
        match_threshold=match_threshold,
        damage_threshold=damage_threshold,
    )


def _merge_analysis_results(results: list[AnalysisResult]) -> AnalysisResult:
    if not results:
        raise ValueError("No analysis results")
    if len(results) == 1:
        return results[0]
    best = max(results, key=lambda r: r.match_score)
    worst_quality = all(r.quality_ok for r in results)
    max_damage = max(r.damage_score for r in results)
    evidence = []
    for r in results:
        evidence.extend(r.evidence)
    return AnalysisResult(
        match_score=best.match_score,
        damage_score=max_damage,
        quality_ok=worst_quality,
        evidence=evidence,
        model_name=best.model_name,
        prompt_version=best.prompt_version,
        raw={"images": [r.raw for r in results]},
    )


def _reference_embedding(session: Session, case: ReturnCase) -> np.ndarray:
    product_ids = [item.product_id for item in case.items]
    if not product_ids:
        raise ValueError("Return case has no items")
    product = session.get(Product, product_ids[0])
    if product is None or product.embedding is None:
        raise ValueError("Product reference embedding missing")
    return np.asarray(product.embedding, dtype=np.float32)


def _analyze_case_images(
    session: Session,
    case: ReturnCase,
    provider: VisionProvider,
    breaker: CircuitBreaker,
    reference_embedding: np.ndarray,
) -> AnalysisResult:
    images = list(case.images)
    if not images:
        raise ValueError("Return case has no images")

    results: list[AnalysisResult] = []
    temp_paths: list[Path] = []
    try:
        for image in images:
            path = download_to_temp(image.object_key)
            temp_paths.append(path)
            partial = breaker.call(
                lambda p=path, img=image: provider.analyze(
                    p,
                    reference_embedding,
                    image_id=img.id,
                )
            )
            results.append(partial)
        return _merge_analysis_results(results)
    finally:
        for path in temp_paths:
            path.unlink(missing_ok=True)


def _handle_analysis_unavailable(
    session: Session,
    case: ReturnCase,
    tenant_id: UUID,
) -> AIAnalysis:
    before = _case_state_snapshot(case)
    if case.status != ReturnCaseStatus.analyzing:
        if case.status == ReturnCaseStatus.submitted:
            apply_transition(
                case.status,
                ReturnCaseStatus.analyzing,
                Role.admin,
                system=True,
            )
            case = repo.update_case_versioned(
                session,
                case.id,
                version=case.version,
                values={"status": ReturnCaseStatus.analyzing},
            )
        else:
            logger.warning(
                "analysis.unavailable for case %s in status %s",
                case.id,
                case.status.value,
            )
    apply_transition(
        case.status,
        ReturnCaseStatus.pending_review,
        Role.admin,
        system=True,
    )
    repo.update_case_versioned(
        session,
        case.id,
        version=case.version,
        values={
            "status": ReturnCaseStatus.pending_review,
            "analysis_unavailable": True,
        },
    )
    session.refresh(case)

    decision = Decision(
        tenant_id=tenant_id,
        return_case_id=case.id,
        source=DecisionSource.ai,
        outcome=DecisionOutcome.needs_review,
        rule_ids=[_ANALYSIS_RULE_UNAVAILABLE],
        explanation="Automated vision analysis is temporarily unavailable; routed for human review.",
        input_snapshot={"analysis_unavailable": True},
    )
    session.add(decision)

    stub = AIAnalysis(
        tenant_id=tenant_id,
        return_case_id=case.id,
        idempotency_key=_idempotency_key(case.id),
        match_score=None,
        damage_score=None,
        quality_ok=None,
        calibrated_match=None,
        calibrated_damage=None,
        evidence={"items": []},
        model_name="unavailable",
        prompt_version="n/a",
        raw={"analysis_unavailable": True},
    )
    session.add(stub)
    session.flush()

    repo.add_case_event(
        session,
        tenant_id=tenant_id,
        return_case_id=case.id,
        event_type="analysis.unavailable",
        actor_user_id=None,
        before_state=before,
        after_state=_case_state_snapshot(case),
        payload={"analysis_id": str(stub.id)},
    )
    return stub


def run_analysis_for_case(
    session: Session,
    case_id: UUID,
    tenant_id: UUID,
    provider: VisionProvider,
    breaker: CircuitBreaker,
) -> AIAnalysis:
    """Idempotent AI analysis + decision for a return case."""
    existing = get_existing_analysis(session, tenant_id, case_id)
    if existing is not None:
        return existing

    case = repo.require_case(session, case_id)
    if case.tenant_id != tenant_id:
        raise ValueError("Tenant mismatch for return case")

    if case.status == ReturnCaseStatus.submitted:
        apply_transition(
            case.status,
            ReturnCaseStatus.analyzing,
            Role.admin,
            system=True,
        )
        case = repo.update_case_versioned(
            session,
            case.id,
            version=case.version,
            values={"status": ReturnCaseStatus.analyzing},
        )

    if breaker.is_open:
        return _handle_analysis_unavailable(session, case, tenant_id)

    try:
        ref = _reference_embedding(session, case)
        result = _analyze_case_images(session, case, provider, breaker, ref)
    except CircuitBreakerOpen:
        return _handle_analysis_unavailable(session, case, tenant_id)
    except Exception as exc:
        logger.exception("Analysis failed for case %s: %s", case_id, exc)
        breaker.record_failure()
        raise

    cal_match, cal_damage = calibrate_scores(result.match_score, result.damage_score)
    thresholds = load_thresholds()

    engine_decision = _evaluate_decision(
        reason=case.customer_reason,
        similarity=cal_match,
        damage=cal_damage,
        policy_eligible=case.policy_eligible,
        quality_ok=result.quality_ok,
        thresholds=thresholds,
    )
    outcome = _verdict_to_outcome(engine_decision.verdict)

    analysis = AIAnalysis(
        tenant_id=tenant_id,
        return_case_id=case.id,
        idempotency_key=_idempotency_key(case.id),
        match_score=result.match_score,
        damage_score=result.damage_score,
        quality_ok=result.quality_ok,
        calibrated_match=cal_match,
        calibrated_damage=cal_damage,
        evidence={"items": [e.model_dump(mode="json") for e in result.evidence]},
        model_name=result.model_name,
        prompt_version=result.prompt_version,
        raw=result.raw,
    )
    session.add(analysis)
    session.flush()

    input_snapshot = {
        "reason": case.customer_reason,
        "similarity": cal_match,
        "damage": cal_damage,
        "policy_eligible": case.policy_eligible,
        "quality_ok": result.quality_ok,
        "match_threshold": thresholds.get("match_threshold", 0.75),
        "damage_threshold": thresholds.get("damage_threshold", 0.60),
        "raw_match": result.match_score,
        "raw_damage": result.damage_score,
    }

    session.add(
        Decision(
            tenant_id=tenant_id,
            return_case_id=case.id,
            source=DecisionSource.ai,
            outcome=outcome,
            rule_ids=[engine_decision.rule_id],
            explanation=engine_decision.explanation,
            model_name=result.model_name,
            prompt_version=result.prompt_version,
            input_snapshot=input_snapshot,
        )
    )

    before = _case_state_snapshot(case)
    target_status = (
        ReturnCaseStatus.approved
        if outcome == DecisionOutcome.auto_approved
        else ReturnCaseStatus.pending_review
    )
    apply_transition(case.status, target_status, Role.admin, system=True)

    repo.update_case_versioned(
        session,
        case.id,
        version=case.version,
        values={"status": target_status},
    )
    session.refresh(case)

    repo.add_case_event(
        session,
        tenant_id=tenant_id,
        return_case_id=case.id,
        event_type="analysis.completed",
        actor_user_id=None,
        before_state=before,
        after_state=_case_state_snapshot(case),
        payload={
            "analysis_id": str(analysis.id),
            "outcome": outcome.value,
            "rule_id": engine_decision.rule_id,
        },
    )
    return analysis


def replay_decision_from_snapshot(session: Session, decision_id: UUID) -> bool:
    decision = session.get(Decision, decision_id)
    if decision is None:
        raise ValueError("Decision not found")
    snap = decision.input_snapshot
    if snap.get("analysis_unavailable"):
        return (
            decision.outcome == DecisionOutcome.needs_review
            and decision.rule_ids == [_ANALYSIS_RULE_UNAVAILABLE]
        )

    thresholds = load_thresholds()
    engine = _evaluate_decision(
        reason=snap["reason"],
        similarity=float(snap["similarity"]),
        damage=float(snap["damage"]),
        policy_eligible=bool(snap["policy_eligible"]),
        quality_ok=bool(snap.get("quality_ok", True)),
        thresholds=thresholds,
    )
    expected_outcome = _verdict_to_outcome(engine.verdict)
    rule_ids = decision.rule_ids or []
    expected_rule = engine.rule_id
    return (
        decision.outcome == expected_outcome
        and (not rule_ids or rule_ids[0] == expected_rule)
        and decision.explanation == engine.explanation
    )