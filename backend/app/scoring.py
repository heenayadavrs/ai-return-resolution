"""
Local open_clip scoring — isolated from business rules.
Loads the model once at startup as a module-level singleton.
"""

from __future__ import annotations

import logging
import threading
from pathlib import Path

import numpy as np
from PIL import Image

from app.config import get_settings, load_damage_prompts

logger = logging.getLogger(__name__)

_lock = threading.Lock()
_model = None
_preprocess = None
_tokenizer = None
_device = "cpu"
_loaded = False


def is_model_loaded() -> bool:
    return _loaded


def load_model() -> None:
    """Load open_clip once. Safe to call multiple times."""
    global _model, _preprocess, _tokenizer, _device, _loaded
    if _loaded:
        return
    with _lock:
        if _loaded:
            return
        settings = get_settings()
        import open_clip
        import torch

        _device = "cuda" if torch.cuda.is_available() else "cpu"
        logger.info(
            "Loading open_clip %s / %s on %s …",
            settings.clip_model,
            settings.clip_pretrained,
            _device,
        )
        model, _, preprocess = open_clip.create_model_and_transforms(
            settings.clip_model,
            pretrained=settings.clip_pretrained,
            device=_device,
        )
        model.eval()
        _model = model
        _preprocess = preprocess
        _tokenizer = open_clip.get_tokenizer(settings.clip_model)
        _loaded = True
        logger.info("open_clip loaded")


def _ensure_loaded() -> None:
    if not _loaded:
        load_model()


def embed_image(image_path: Path | str) -> np.ndarray:
    """Return L2-normalized embedding vector (512-d for ViT-B-32)."""
    _ensure_loaded()
    import torch

    image = Image.open(image_path).convert("RGB")
    tensor = _preprocess(image).unsqueeze(0).to(_device)
    with torch.no_grad():
        features = _model.encode_image(tensor)
        features = features / features.norm(dim=-1, keepdim=True)
    return features.cpu().numpy().astype(np.float32).flatten()


def cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    a = a.astype(np.float32).flatten()
    b = b.astype(np.float32).flatten()
    denom = float(np.linalg.norm(a) * np.linalg.norm(b))
    if denom == 0.0:
        return 0.0
    return float(np.dot(a, b) / denom)


def catalog_match_score(
    returned_image: Path | str,
    reference_embedding: np.ndarray | list[float],
) -> float:
    emb = embed_image(returned_image)
    ref = np.asarray(reference_embedding, dtype=np.float32)
    return cosine_similarity(emb, ref)


def damage_likelihood(image_path: Path | str) -> float:
    """
    Zero-shot damage score: softmax probability mass over damage prompts
    divided by (damage + intact) prompt mass.
    """
    _ensure_loaded()
    import torch

    prompts_cfg = load_damage_prompts()
    damage_prompts = prompts_cfg["damage_prompts"]
    intact_prompts = prompts_cfg["intact_prompts"]
    all_prompts = damage_prompts + intact_prompts

    image = Image.open(image_path).convert("RGB")
    image_tensor = _preprocess(image).unsqueeze(0).to(_device)
    text_tokens = _tokenizer(all_prompts).to(_device)

    with torch.no_grad():
        image_features = _model.encode_image(image_tensor)
        text_features = _model.encode_text(text_tokens)
        image_features = image_features / image_features.norm(dim=-1, keepdim=True)
        text_features = text_features / text_features.norm(dim=-1, keepdim=True)
        logits = (100.0 * image_features @ text_features.T).softmax(dim=-1)
        probs = logits.cpu().numpy().flatten()

    damage_mass = float(probs[: len(damage_prompts)].sum())
    intact_mass = float(probs[len(damage_prompts) :].sum())
    total = damage_mass + intact_mass
    if total <= 0:
        return 0.0
    return damage_mass / total
