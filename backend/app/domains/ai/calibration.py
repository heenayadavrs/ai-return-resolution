"""Score calibration stubs (temperature scaling / isotonic)."""

from __future__ import annotations

import logging
import pickle
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

import numpy as np

from app.core.settings import get_settings

logger = logging.getLogger(__name__)


class Calibrator(Protocol):
    def transform(self, score: float) -> float: ...


@dataclass
class IdentityCalibrator:
    def transform(self, score: float) -> float:
        return float(score)


@dataclass
class TemperatureCalibrator:
    temperature: float = 1.0

    def transform(self, score: float) -> float:
        t = max(self.temperature, 1e-6)
        # Map [0,1] scores through logit temperature scaling, then back to [0,1].
        eps = 1e-6
        p = min(max(score, eps), 1.0 - eps)
        logit = np.log(p / (1.0 - p))
        scaled = 1.0 / (1.0 + np.exp(-logit / t))
        return float(scaled)


def fit_calibrator(
    scores: list[float],
    labels: list[int],
    *,
    method: str = "identity",
) -> Calibrator:
    """Fit a calibrator from labeled validation scores (stub implementations)."""
    if method == "temperature" and scores and labels:
        # Placeholder: use fixed temperature until a real fit is wired.
        return TemperatureCalibrator(temperature=1.0)
    if method == "isotonic":
        # Isotonic regression stub — identity until sklearn dependency is added.
        return IdentityCalibrator()
    return IdentityCalibrator()


def apply_calibration(score: float, calibrator: Calibrator | None) -> float:
    if calibrator is None:
        return float(score)
    return calibrator.transform(float(score))


def _calibration_path() -> Path:
    return get_settings().config_dir / "calibration.pkl"


def load_calibrator() -> Calibrator | None:
    path = _calibration_path()
    if not path.is_file():
        return None
    try:
        with path.open("rb") as f:
            obj = pickle.load(f)
        if isinstance(obj, dict) and "match" in obj and "damage" in obj:
            return obj  # type: ignore[return-value]
        return obj  # type: ignore[return-value]
    except Exception as exc:
        logger.warning("Failed to load calibration from %s: %s", path, exc)
        return None


def save_calibrator(payload: Any) -> None:
    path = _calibration_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as f:
        pickle.dump(payload, f)


def _pick_calibrator(
    bundle: Any, field: str,
) -> Calibrator | None:
    if bundle is None:
        return None
    if isinstance(bundle, dict):
        cal = bundle.get(field)
        if cal is not None:
            return cal
    if hasattr(bundle, "transform"):
        return bundle
    return None


def calibrate_scores(match: float, damage: float) -> tuple[float, float]:
    bundle = load_calibrator()
    match_cal = _pick_calibrator(bundle, "match")
    damage_cal = _pick_calibrator(bundle, "damage")
    if match_cal is None and damage_cal is None:
        match_cal = IdentityCalibrator()
        damage_cal = IdentityCalibrator()
    if match_cal is None:
        match_cal = IdentityCalibrator()
    if damage_cal is None:
        damage_cal = IdentityCalibrator()
    return (
        apply_calibration(match, match_cal),
        apply_calibration(damage, damage_cal),
    )