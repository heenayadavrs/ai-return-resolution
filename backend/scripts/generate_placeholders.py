"""Generate distinct placeholder catalog + evidence images for local demo.

Prefer: python scripts/build_evaluation_dataset.py
This script remains as a thin wrapper that regenerates images from products.csv.
"""

from __future__ import annotations

import csv
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[2]
PRODUCTS_CSV = ROOT / "data" / "catalog" / "products.csv"
CATALOG_IMAGES = ROOT / "data" / "catalog" / "images"
EVIDENCE = ROOT / "data" / "evidence"

PRODUCT_COLORS: dict[str, tuple[int, int, int]] = {
    "KRT-204": (62, 120, 160),
    "SHOE-118": (40, 40, 45),
    "MUG-045": (200, 80, 60),
    "BAG-331": (180, 150, 90),
    "WATCH-077": (90, 90, 95),
    "LAMP-012": (220, 200, 140),
    "BOTTLE-501": (70, 130, 180),
    "HEADPH-209": (30, 30, 35),
}


def _font(size: int = 28):
    try:
        return ImageFont.truetype("arial.ttf", size)
    except OSError:
        return ImageFont.load_default()


def make_product(path: Path, label: str, color: tuple[int, int, int], *, damaged: bool = False) -> None:
    img = Image.new("RGB", (384, 384), color)
    draw = ImageDraw.Draw(img)
    inset = 40 + (sum(color) % 40)
    draw.rectangle([inset, inset, 384 - inset, 384 - inset], outline=(255, 255, 255), width=6)
    draw.ellipse([120, 120, 264, 264], outline=(255, 255, 255), width=4)
    draw.text((24, 24), label, fill=(255, 255, 255), font=_font(26))
    if damaged:
        draw.line([(40, 60), (340, 320)], fill=(180, 20, 20), width=10)
        draw.polygon([(200, 80), (260, 140), (180, 160)], fill=(90, 40, 20))
        draw.text((24, 330), "DAMAGED", fill=(255, 220, 220), font=_font(22))
    else:
        draw.text((24, 330), "CLEAN", fill=(220, 255, 220), font=_font(22))
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, format="JPEG", quality=90)


def load_products() -> list[dict]:
    if not PRODUCTS_CSV.exists():
        raise SystemExit(f"Missing {PRODUCTS_CSV}")
    with PRODUCTS_CSV.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def main() -> None:
    products = load_products()
    CATALOG_IMAGES.mkdir(parents=True, exist_ok=True)
    EVIDENCE.mkdir(parents=True, exist_ok=True)

    for item in products:
        pid = item["product_id"]
        color = PRODUCT_COLORS.get(pid, (100, 100, 100))
        ref = ROOT / "data" / "catalog" / item["catalog_image"]
        make_product(ref, pid, color, damaged=False)
        make_product(EVIDENCE / f"{pid}_match_clean.jpg", pid, color, damaged=False)
        make_product(EVIDENCE / f"{pid}_match_damaged.jpg", pid, color, damaged=True)

    # Shared named evidence fixtures used by return_cases.csv
    primary = products[0]["product_id"]
    secondary = products[1]["product_id"]
    p_color = PRODUCT_COLORS[primary]
    s_color = PRODUCT_COLORS[secondary]

    make_product(EVIDENCE / "correct_item.jpg", primary, p_color, damaged=False)
    make_product(EVIDENCE / "clean_item.jpg", primary, p_color, damaged=False)
    make_product(EVIDENCE / "wrong_color.jpg", primary, (20, 160, 80), damaged=False)
    make_product(EVIDENCE / "wrong_product.jpg", secondary, s_color, damaged=False)
    make_product(EVIDENCE / "torn_seam.jpg", primary, p_color, damaged=True)
    make_product(EVIDENCE / "fabric_stain.jpg", primary, p_color, damaged=True)
    make_product(EVIDENCE / "missing_button.jpg", primary, p_color, damaged=True)
    make_product(EVIDENCE / "cracked_surface.jpg", primary, p_color, damaged=True)
    make_product(EVIDENCE / "water_damage.jpg", primary, p_color, damaged=True)
    make_product(EVIDENCE / "scuffed_item.jpg", primary, p_color, damaged=True)
    make_product(EVIDENCE / "dented_item.jpg", primary, p_color, damaged=True)
    make_product(EVIDENCE / "faded_color.jpg", primary, p_color, damaged=True)
    make_product(EVIDENCE / "dirty_item.jpg", primary, p_color, damaged=True)
    make_product(EVIDENCE / "packaging_damage.jpg", primary, p_color, damaged=True)
    make_product(EVIDENCE / "wrong_size_label.jpg", primary, p_color, damaged=True)

    blurry = Image.open(EVIDENCE / "correct_item.jpg").filter(ImageFilter.GaussianBlur(8))
    blurry.save(EVIDENCE / "blurry_image.jpg", format="JPEG", quality=90)

    occluded = Image.open(EVIDENCE / "correct_item.jpg")
    draw = ImageDraw.Draw(occluded)
    draw.rectangle([0, 0, 384, 200], fill=(20, 20, 20))
    occluded.save(EVIDENCE / "occluded_item.jpg", format="JPEG", quality=90)

    partial = Image.new("RGB", (384, 384), (240, 240, 240))
    crop = Image.open(EVIDENCE / "correct_item.jpg").crop((80, 80, 280, 280)).resize((200, 200))
    partial.paste(crop, (92, 92))
    partial.save(EVIDENCE / "partial_view.jpg", format="JPEG", quality=90)

    # Demo mismatch: primary order, secondary photo
    make_product(EVIDENCE / f"{primary}_mismatch.jpg", secondary, s_color, damaged=False)

    # Keep flat catalog copies for older paths that expected data/catalog/SKU.jpg
    for item in products:
        pid = item["product_id"]
        src = ROOT / "data" / "catalog" / item["catalog_image"]
        flat = ROOT / "data" / "catalog" / f"{pid}.jpg"
        if src.exists():
            flat.write_bytes(src.read_bytes())

    print(f"Generated {len(products)} catalog refs + evidence fixtures in {CATALOG_IMAGES} / {EVIDENCE}")


if __name__ == "__main__":
    main()
