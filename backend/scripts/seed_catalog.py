"""Seed catalog_items with reference embeddings from open_clip.

Reads data/catalog/products.csv (preferred) or falls back to manifest.json.
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import get_settings
from app.db import SessionLocal, init_db
from app.models import CatalogItem
from app.scoring import embed_image, load_model

PRODUCTS_CSV = ROOT / "data" / "catalog" / "products.csv"
MANIFEST_JSON = ROOT / "data" / "catalog" / "manifest.json"


def load_catalog_rows() -> list[dict]:
    if PRODUCTS_CSV.exists():
        with PRODUCTS_CSV.open(encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f))
        return [
            {
                "sku": r["product_id"],
                "name": r["product_name"],
                "category": r["category"],
                "reference_image": r["catalog_image"],
            }
            for r in rows
        ]
    if MANIFEST_JSON.exists():
        return json.loads(MANIFEST_JSON.read_text(encoding="utf-8"))
    raise SystemExit(f"Missing catalog source: {PRODUCTS_CSV} or {MANIFEST_JSON}")


def resolve_image(catalog_dir: Path, reference_image: str) -> Path:
    """Resolve images/SKU.jpg under catalog_dir, with flat SKU.jpg fallback."""
    candidate = catalog_dir / reference_image
    if candidate.exists():
        return candidate
    flat = catalog_dir / Path(reference_image).name
    if flat.exists():
        return flat
    raise SystemExit(f"Missing reference image: {candidate}")


def main() -> None:
    settings = get_settings()
    manifest = load_catalog_rows()
    init_db()
    load_model()

    with SessionLocal() as db:
        for item in manifest:
            image_path = resolve_image(settings.catalog_dir, item["reference_image"])
            print(f"Embedding {item['sku']} …")
            emb = embed_image(image_path).tolist()
            existing = db.get(CatalogItem, item["sku"])
            if existing:
                existing.name = item["name"]
                existing.category = item["category"]
                existing.reference_image_path = str(image_path)
                existing.reference_embedding = emb
            else:
                db.add(
                    CatalogItem(
                        sku=item["sku"],
                        name=item["name"],
                        category=item["category"],
                        reference_image_path=str(image_path),
                        reference_embedding=emb,
                    )
                )
        db.commit()
        print(f"Seeded {len(manifest)} catalog items with embeddings.")


if __name__ == "__main__":
    main()
