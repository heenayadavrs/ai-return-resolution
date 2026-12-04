"""Vision provider abstraction — isolated from business rules."""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any
from uuid import UUID

import numpy as np
from pydantic import BaseModel, Field

from app.config import get_settings, load_damage_prompts, load_thresholds
from app.scoring import catalog_match_score, damage_likelihood

logger = logging.getLogger(__name__)


class CircuitOpenSimulationError(RuntimeError):
    """Raised when FakeVisionProvider simulates an open circuit."""


class EvidenceItem(BaseModel):
    image_id: UUID | None = None
    region_or_note: str
    rationale: str


class AnalysisResult(BaseModel):
    match_score: float
    damage_score: float
    quality_ok: bool
    evidence: list[EvidenceItem] = Field(default_factory=list)
    model_name: str
    prompt_version: str
    raw: dict[str, Any] = Field(default_factory=dict)


class VisionProvider(ABC):
    @abstractmethod
    def analyze(
        self,
        image_path: Path | str,
        reference_embedding: np.ndarray | list[float],
        *,
        image_id: UUID | None = None,
    ) -> AnalysisResult:
        ...


def _quality_ok_from_match(match_score: float) -> bool:
    thresholds = load_thresholds()
    minimum = float(thresholds.get("min_image_quality_similarity", 0.15))
    return match_score >= minimum


class OpenClipProvider(VisionProvider):
    def __init__(self) -> None:
        settings = get_settings()
        self._model_name = f"{settings.clip_model}/{settings.clip_pretrained}"
        prompts_cfg = load_damage_prompts()
        self._prompt_version = str(prompts_cfg.get("version", "1.0.0"))

    def analyze(
        self,
        image_path: Path | str,
        reference_embedding: np.ndarray | list[float],
        *,
        image_id: UUID | None = None,
    ) -> AnalysisResult:
        path = Path(image_path)
        try:
            match_score = catalog_match_score(path, reference_embedding)
            damage_score = damage_likelihood(path)
            quality_ok = _quality_ok_from_match(match_score)
        except OSError as exc:
            logger.warning("Image decode failed for %s: %s", path, exc)
            return AnalysisResult(
                match_score=0.0,
                damage_score=0.0,
                quality_ok=False,
                evidence=[
                    EvidenceItem(
                        image_id=image_id,
                        region_or_note="full_frame",
                        rationale=f"Image could not be decoded: {exc}",
                    )
                ],
                model_name=self._model_name,
                prompt_version=self._prompt_version,
                raw={"error": str(exc)},
            )

        evidence = [
            EvidenceItem(
                image_id=image_id,
                region_or_note="full_frame",
                rationale=(
                    f"Catalog cosine similarity {match_score:.3f}; "
                    f"damage likelihood {damage_score:.3f}."
                ),
            )
        ]
        return AnalysisResult(
            match_score=match_score,
            damage_score=damage_score,
            quality_ok=quality_ok,
            evidence=evidence,
            model_name=self._model_name,
            prompt_version=self._prompt_version,
            raw={
                "match_score": match_score,
                "damage_score": damage_score,
                "quality_ok": quality_ok,
            },
        )


class FakeVisionProvider(VisionProvider):
    """Configurable provider for tests and local worker without GPU."""

    def __init__(
        self,
        *,
        match_score: float = 0.92,
        damage_score: float = 0.12,
        quality_ok: bool = True,
        model_name: str = "fake-vision",
        prompt_version: str = "test",
        raise_on_analyze: bool = False,
        simulate_circuit_open: bool = False,
    ) -> None:
        self.match_score = match_score
        self.damage_score = damage_score
        self.quality_ok = quality_ok
        self.model_name = model_name
        self.prompt_version = prompt_version
        self.raise_on_analyze = raise_on_analyze
        self.simulate_circuit_open = simulate_circuit_open

    def analyze(
        self,
        image_path: Path | str,
        reference_embedding: np.ndarray | list[float],
        *,
        image_id: UUID | None = None,
    ) -> AnalysisResult:
        if self.simulate_circuit_open:
            raise CircuitOpenSimulationError("fake provider circuit open")
        if self.raise_on_analyze:
            raise RuntimeError("fake provider failure")

        return AnalysisResult(
            match_score=self.match_score,
            damage_score=self.damage_score,
            quality_ok=self.quality_ok,
            evidence=[
                EvidenceItem(
                    image_id=image_id,
                    region_or_note="full_frame",
                    rationale="Fake vision scores (test double).",
                )
            ],
            model_name=self.model_name,
            prompt_version=self.prompt_version,
            raw={
                "path": str(image_path),
                "reference_dim": len(np.asarray(reference_embedding).flatten()),
            },
        )