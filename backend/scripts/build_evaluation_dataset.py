"""Build the evaluation dataset from the immutable Kaggle raw CSV.

Does NOT modify data/raw/ecommerce_returns.csv.
Writes:
  data/catalog/products.csv          (if missing; usually checked in)
  data/catalog/images/*.jpg
  data/evidence/*.jpg
  data/processed/return_cases.csv
  data/evaluation/expected_cases.csv
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pandas as pd
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.decision import decide  # noqa: E402
from app.models import CustomerReason  # noqa: E402

RAW_CSV = ROOT / "data" / "raw" / "ecommerce_returns.csv"
PRODUCTS_CSV = ROOT / "data" / "catalog" / "products.csv"
PROCESSED_CSV = ROOT / "data" / "processed" / "return_cases.csv"
EXPECTED_CSV = ROOT / "data" / "evaluation" / "expected_cases.csv"
POLICY_JSON = ROOT / "backend" / "config" / "return_policy.json"
CATALOG_IMAGES = ROOT / "data" / "catalog" / "images"
EVIDENCE_DIR = ROOT / "data" / "evidence"

SAMPLE_SIZE = 72
SAMPLE_SEED = 42
MATCH_THRESHOLD = 0.75
DAMAGE_THRESHOLD = 0.60

# RGB signatures for distinct CLIP-friendly placeholders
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

CATEGORY_TO_PRODUCTS: dict[str, list[str]] = {
    "Clothing": ["KRT-204", "SHOE-118", "BAG-331"],
    "Electronics": ["WATCH-077", "HEADPH-209"],
    "Home": ["MUG-045", "LAMP-012"],
    "Books": ["BAG-331", "BOTTLE-501"],
    "Toys": ["BOTTLE-501", "MUG-045", "BAG-331"],
}

REASON_MAP = {
    "Changed mind": "not_liked",
    "Wrong item": "wrong_item",
    "Defective": "defective",
}

# Reusable evidence fixtures (15–20)
EVIDENCE_FIXTURES = [
    "correct_item.jpg",
    "clean_item.jpg",
    "wrong_color.jpg",
    "wrong_product.jpg",
    "torn_seam.jpg",
    "fabric_stain.jpg",
    "missing_button.jpg",
    "cracked_surface.jpg",
    "water_damage.jpg",
    "scuffed_item.jpg",
    "dented_item.jpg",
    "faded_color.jpg",
    "dirty_item.jpg",
    "blurry_image.jpg",
    "occluded_item.jpg",
    "partial_view.jpg",
    "packaging_damage.jpg",
    "wrong_size_label.jpg",
]

# Gold evaluation matrix: covers six scenario families + T01–T10 branches
GOLD_CASES = [
    # 1. Didn't like / doesn't fit (auto approve)
    {
        "case_id": "G01",
        "expected_issue": "preference_match_clean",
        "customer_reason": "not_liked",
        "catalog_match_score": 0.91,
        "damage_score": 0.12,
        "policy_eligible": True,
        "evidence_image": "correct_item.jpg",
        "product_id": "KRT-204",
        "scenario_family": "didnt_like_doesnt_fit",
    },
    {
        "case_id": "G02",
        "expected_issue": "fit_match_clean",
        "customer_reason": "doesnt_fit",
        "catalog_match_score": 0.88,
        "damage_score": 0.10,
        "policy_eligible": True,
        "evidence_image": "clean_item.jpg",
        "product_id": "SHOE-118",
        "scenario_family": "didnt_like_doesnt_fit",
    },
    # 2. Wrong item received (seller fault)
    {
        "case_id": "G03",
        "expected_issue": "wrong_item_mismatch",
        "customer_reason": "wrong_item",
        "catalog_match_score": 0.32,
        "damage_score": 0.20,
        "policy_eligible": True,
        "evidence_image": "wrong_product.jpg",
        "product_id": "KRT-204",
        "scenario_family": "wrong_item_received",
    },
    {
        "case_id": "G04",
        "expected_issue": "wrong_item_mismatch",
        "customer_reason": "wrong_item",
        "catalog_match_score": 0.35,
        "damage_score": 0.18,
        "policy_eligible": True,
        "evidence_image": "wrong_color.jpg",
        "product_id": "BAG-331",
        "scenario_family": "wrong_item_received",
    },
    # 3. Defective / damaged (seller fault)
    {
        "case_id": "G05",
        "expected_issue": "defect_visible",
        "customer_reason": "defective",
        "catalog_match_score": 0.91,
        "damage_score": 0.78,
        "policy_eligible": True,
        "evidence_image": "torn_seam.jpg",
        "product_id": "KRT-204",
        "scenario_family": "defective_damaged",
    },
    {
        "case_id": "G06",
        "expected_issue": "defect_visible",
        "customer_reason": "defective",
        "catalog_match_score": 0.86,
        "damage_score": 0.74,
        "policy_eligible": True,
        "evidence_image": "cracked_surface.jpg",
        "product_id": "MUG-045",
        "scenario_family": "defective_damaged",
    },
    # 4. Wrong-item claim but catalog matches
    {
        "case_id": "G07",
        "expected_issue": "wrong_item_claim_but_matches",
        "customer_reason": "wrong_item",
        "catalog_match_score": 0.90,
        "damage_score": 0.15,
        "policy_eligible": True,
        "evidence_image": "correct_item.jpg",
        "product_id": "MUG-045",
        "scenario_family": "wrong_item_claim_matches",
    },
    # 5. Defective claim but no visible damage
    {
        "case_id": "G08",
        "expected_issue": "defect_claim_no_visible_damage",
        "customer_reason": "defective",
        "catalog_match_score": 0.89,
        "damage_score": 0.22,
        "policy_eligible": True,
        "evidence_image": "clean_item.jpg",
        "product_id": "BAG-331",
        "scenario_family": "defect_claim_no_damage",
    },
    # 6. Contradictory / suspicious → human / fraud review
    {
        "case_id": "G09",
        "expected_issue": "benign_reason_mismatch",
        "customer_reason": "not_liked",
        "catalog_match_score": 0.28,
        "damage_score": 0.18,
        "policy_eligible": True,
        "evidence_image": "wrong_product.jpg",
        "product_id": "WATCH-077",
        "scenario_family": "contradictory_suspicious",
    },
    {
        "case_id": "G10",
        "expected_issue": "benign_reason_mismatch",
        "customer_reason": "doesnt_fit",
        "catalog_match_score": 0.25,
        "damage_score": 0.14,
        "policy_eligible": True,
        "evidence_image": "wrong_product.jpg",
        "product_id": "LAMP-012",
        "scenario_family": "contradictory_suspicious",
    },
    {
        "case_id": "G11",
        "expected_issue": "benign_reason_damage",
        "customer_reason": "not_liked",
        "catalog_match_score": 0.87,
        "damage_score": 0.72,
        "policy_eligible": True,
        "evidence_image": "fabric_stain.jpg",
        "product_id": "BOTTLE-501",
        "scenario_family": "contradictory_suspicious",
    },
    {
        "case_id": "G12",
        "expected_issue": "defect_catalog_mismatch",
        "customer_reason": "defective",
        "catalog_match_score": 0.30,
        "damage_score": 0.80,
        "policy_eligible": True,
        "evidence_image": "wrong_product.jpg",
        "product_id": "HEADPH-209",
        "scenario_family": "contradictory_suspicious",
    },
]

RESPONSIBILITY = {
    "auto_approved": "customer",
    "seller_fault": "seller",
    "needs_review": "undetermined",
    "fraud_review": "customer_suspect",
}


def _font(size: int = 28):
    try:
        return ImageFont.truetype("arial.ttf", size)
    except OSError:
        return ImageFont.load_default()


def load_policy() -> dict:
    return json.loads(POLICY_JSON.read_text(encoding="utf-8"))


def load_products() -> pd.DataFrame:
    if not PRODUCTS_CSV.exists():
        raise SystemExit(f"Missing products catalog: {PRODUCTS_CSV}")
    return pd.read_csv(PRODUCTS_CSV)


def inspect_raw(df: pd.DataFrame) -> None:
    print("=== Step 2 - Inspect columns ===")
    print("shape:", df.shape)
    print("columns:", df.columns.tolist())
    print(df.head())
    print("Return_Reason value_counts:")
    print(df["Return_Reason"].value_counts(dropna=False))
    print("Return_Status value_counts:")
    print(df["Return_Status"].value_counts(dropna=False))


def map_product_id(category: str, order_id: str) -> str:
    pool = CATEGORY_TO_PRODUCTS.get(category, ["KRT-204"])
    digest = int(hashlib.md5(order_id.encode()).hexdigest(), 16)
    return pool[digest % len(pool)]


def assign_customer_reason(source_reason: str, order_id: str) -> str:
    base = REASON_MAP[source_reason]
    if source_reason == "Changed mind":
        # Split preference cases between not_liked and doesnt_fit for matrix coverage
        digest = int(hashlib.md5(f"reason:{order_id}".encode()).hexdigest(), 16)
        return "doesnt_fit" if digest % 3 == 0 else "not_liked"
    return base


def scenario_for_row(
    customer_reason: str,
    policy_eligible: bool,
    row_index: int,
) -> dict:
    """Assign seeded evidence + scores so the sample covers the decision matrix."""
    if not policy_eligible:
        return {
            "evidence_image": "blurry_image.jpg",
            "catalog_match_score": 0.85,
            "damage_score": 0.10,
            "scenario_bucket": "policy_ineligible",
        }

    # Rotate buckets within each reason to cover all matrix branches
    if customer_reason in {"not_liked", "doesnt_fit"}:
        buckets = [
            ("correct_item.jpg", 0.91, 0.12, "benign_match"),
            ("clean_item.jpg", 0.88, 0.10, "benign_match"),
            ("wrong_product.jpg", 0.28, 0.18, "benign_mismatch"),
            ("fabric_stain.jpg", 0.87, 0.72, "benign_damage"),
            ("blurry_image.jpg", 0.42, 0.35, "benign_ambiguous"),
            ("occluded_item.jpg", 0.38, 0.25, "benign_ambiguous"),
        ]
    elif customer_reason == "wrong_item":
        buckets = [
            ("wrong_product.jpg", 0.32, 0.20, "wrong_mismatch"),
            ("wrong_color.jpg", 0.35, 0.18, "wrong_mismatch"),
            ("correct_item.jpg", 0.90, 0.15, "wrong_match"),
            ("clean_item.jpg", 0.88, 0.12, "wrong_match"),
            ("partial_view.jpg", 0.55, 0.22, "wrong_ambiguous"),
        ]
    else:  # defective
        buckets = [
            ("torn_seam.jpg", 0.91, 0.78, "defect_damage"),
            ("cracked_surface.jpg", 0.86, 0.74, "defect_damage"),
            ("water_damage.jpg", 0.84, 0.70, "defect_damage"),
            ("clean_item.jpg", 0.89, 0.22, "defect_no_damage"),
            ("correct_item.jpg", 0.90, 0.18, "defect_no_damage"),
            ("wrong_product.jpg", 0.30, 0.80, "defect_mismatch"),
            ("blurry_image.jpg", 0.40, 0.45, "defect_ambiguous"),
        ]

    evidence, sim, dmg, bucket = buckets[row_index % len(buckets)]
    return {
        "evidence_image": evidence,
        "catalog_match_score": sim,
        "damage_score": dmg,
        "scenario_bucket": bucket,
    }


def customer_note(reason: str, bucket: str) -> str:
    notes = {
        ("not_liked", "benign_match"): "Color is fine but I changed my mind.",
        ("doesnt_fit", "benign_match"): "Fits poorly; requesting exchange or refund.",
        ("not_liked", "benign_mismatch"): "Didn't like it — photo attached.",
        ("doesnt_fit", "benign_mismatch"): "Size issue — returning item.",
        ("not_liked", "benign_damage"): "Not what I wanted; item has a mark.",
        ("wrong_item", "wrong_mismatch"): "Received a completely different product.",
        ("wrong_item", "wrong_match"): "This is the wrong item according to my order.",
        ("defective", "defect_damage"): "Item arrived damaged / defective.",
        ("defective", "defect_no_damage"): "Product is defective but damage may not show in photo.",
        ("defective", "defect_mismatch"): "Defective and does not look like the product I ordered.",
    }
    return notes.get((reason, bucket), f"Customer return: {reason} ({bucket}).")


def make_base_product(label: str, color: tuple[int, int, int]) -> Image.Image:
    img = Image.new("RGB", (384, 384), color)
    draw = ImageDraw.Draw(img)
    inset = 40 + (sum(color) % 40)
    draw.rectangle([inset, inset, 384 - inset, 384 - inset], outline=(255, 255, 255), width=6)
    draw.ellipse([120, 120, 264, 264], outline=(255, 255, 255), width=4)
    draw.text((24, 24), label, fill=(255, 255, 255), font=_font(26))
    draw.text((24, 330), "CATALOG", fill=(220, 255, 220), font=_font(22))
    return img


def save_jpeg(img: Image.Image, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, format="JPEG", quality=90)


def generate_catalog_images(products: pd.DataFrame) -> None:
    CATALOG_IMAGES.mkdir(parents=True, exist_ok=True)
    for _, row in products.iterrows():
        pid = row["product_id"]
        color = PRODUCT_COLORS.get(pid, (100, 100, 100))
        img = make_base_product(pid, color)
        # catalog_image is relative like images/KRT-204.jpg
        rel = Path(row["catalog_image"])
        out = ROOT / "data" / "catalog" / rel
        save_jpeg(img, out)


def generate_evidence_images(products: pd.DataFrame) -> None:
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    # Use first product color as "correct", second as "wrong"
    pids = products["product_id"].tolist()
    primary = pids[0]
    secondary = pids[1]
    primary_color = PRODUCT_COLORS[primary]
    secondary_color = PRODUCT_COLORS[secondary]

    def clean(label: str, color: tuple[int, int, int]) -> Image.Image:
        img = make_base_product(label, color)
        draw = ImageDraw.Draw(img)
        draw.text((24, 330), "CLEAN", fill=(220, 255, 220), font=_font(22))
        return img

    def damaged(label: str, color: tuple[int, int, int], kind: str) -> Image.Image:
        img = make_base_product(label, color)
        draw = ImageDraw.Draw(img)
        if kind == "tear":
            draw.line([(40, 60), (340, 320)], fill=(180, 20, 20), width=10)
            draw.polygon([(200, 80), (260, 140), (180, 160)], fill=(90, 40, 20))
        elif kind == "stain":
            draw.ellipse([80, 100, 180, 200], fill=(90, 60, 30))
            draw.ellipse([200, 180, 300, 280], fill=(70, 50, 20))
        elif kind == "crack":
            draw.line([(60, 80), (180, 200), (120, 300)], fill=(20, 20, 20), width=8)
            draw.line([(200, 60), (280, 250)], fill=(40, 40, 40), width=6)
        elif kind == "water":
            draw.ellipse([100, 120, 280, 280], fill=(40, 80, 140), outline=(20, 40, 80))
        elif kind == "scuff":
            for y in range(100, 300, 25):
                draw.line([(50, y), (330, y + 10)], fill=(180, 180, 180), width=3)
        elif kind == "dent":
            draw.ellipse([140, 140, 240, 240], fill=(60, 60, 70), outline=(30, 30, 35), width=4)
        elif kind == "fade":
            overlay = Image.new("RGB", img.size, (200, 200, 200))
            img = Image.blend(img, overlay, 0.45)
            draw = ImageDraw.Draw(img)
        elif kind == "dirty":
            draw.ellipse([70, 200, 130, 260], fill=(80, 70, 50))
            draw.ellipse([250, 90, 310, 150], fill=(90, 80, 60))
        elif kind == "button":
            draw.ellipse([170, 80, 210, 120], outline=(255, 255, 0), width=4)
            draw.line([(190, 100), (190, 160)], fill=(255, 200, 0), width=3)
            draw.text((140, 170), "MISSING", fill=(255, 220, 100), font=_font(18))
        elif kind == "packaging":
            draw.rectangle([40, 40, 344, 344], outline=(150, 100, 50), width=12)
            draw.line([(40, 40), (344, 344)], fill=(120, 80, 40), width=6)
        elif kind == "size_label":
            draw.rectangle([120, 280, 260, 340], fill=(255, 255, 255), outline=(0, 0, 0), width=2)
            draw.text((140, 295), "SIZE XL", fill=(0, 0, 0), font=_font(20))
        draw.text((24, 330), "DAMAGED", fill=(255, 220, 220), font=_font(22))
        return img

    fixtures: dict[str, Image.Image] = {
        "correct_item.jpg": clean(primary, primary_color),
        "clean_item.jpg": clean(primary, primary_color),
        "wrong_color.jpg": clean(primary, (20, 160, 80)),
        "wrong_product.jpg": clean(secondary, secondary_color),
        "torn_seam.jpg": damaged(primary, primary_color, "tear"),
        "fabric_stain.jpg": damaged(primary, primary_color, "stain"),
        "missing_button.jpg": damaged(primary, primary_color, "button"),
        "cracked_surface.jpg": damaged(primary, primary_color, "crack"),
        "water_damage.jpg": damaged(primary, primary_color, "water"),
        "scuffed_item.jpg": damaged(primary, primary_color, "scuff"),
        "dented_item.jpg": damaged(primary, primary_color, "dent"),
        "faded_color.jpg": damaged(primary, primary_color, "fade"),
        "dirty_item.jpg": damaged(primary, primary_color, "dirty"),
        "packaging_damage.jpg": damaged(primary, primary_color, "packaging"),
        "wrong_size_label.jpg": damaged(primary, primary_color, "size_label"),
    }

    # Inadequate quality fixtures
    blurry = clean(primary, primary_color).filter(ImageFilter.GaussianBlur(radius=8))
    draw = ImageDraw.Draw(blurry)
    draw.text((24, 330), "BLURRY", fill=(255, 255, 180), font=_font(22))
    fixtures["blurry_image.jpg"] = blurry

    occluded = clean(primary, primary_color)
    draw = ImageDraw.Draw(occluded)
    draw.rectangle([0, 0, 384, 200], fill=(20, 20, 20))
    draw.text((24, 330), "OCCLUDED", fill=(255, 180, 180), font=_font(22))
    fixtures["occluded_item.jpg"] = occluded

    partial = Image.new("RGB", (384, 384), (240, 240, 240))
    crop = clean(primary, primary_color).crop((80, 80, 280, 280)).resize((200, 200))
    partial.paste(crop, (92, 92))
    draw = ImageDraw.Draw(partial)
    draw.text((24, 330), "PARTIAL", fill=(80, 80, 80), font=_font(22))
    fixtures["partial_view.jpg"] = partial

    for name, img in fixtures.items():
        save_jpeg(img, EVIDENCE_DIR / name)

    # Also keep SKU-named variants for backward-compatible demo seeding
    for pid in pids:
        color = PRODUCT_COLORS[pid]
        save_jpeg(clean(pid, color), EVIDENCE_DIR / f"{pid}_match_clean.jpg")
        save_jpeg(damaged(pid, color, "tear"), EVIDENCE_DIR / f"{pid}_match_damaged.jpg")
    # Deliberate mismatch used by seed_demo_cases
    save_jpeg(
        clean(secondary, secondary_color),
        EVIDENCE_DIR / f"{primary}_mismatch.jpg",
    )


def build_return_cases(df: pd.DataFrame, products: pd.DataFrame, policy: dict) -> pd.DataFrame:
    window = int(policy["return_window_days"])
    seller_by_product = dict(zip(products["product_id"], products["seller_id"]))

    returned = df[df["Return_Status"] == "Returned"].copy()
    returned = returned[returned["Return_Reason"].isin(REASON_MAP.keys())]
    returned["_days"] = pd.to_numeric(returned["Days_to_Return"], errors="coerce")

    # Deterministic stratified sample: equal per reason, mostly policy-eligible
    per_reason = SAMPLE_SIZE // len(REASON_MAP)
    eligible_per = max(1, int(per_reason * 0.8))
    ineligible_per = per_reason - eligible_per
    samples = []
    for reason in REASON_MAP:
        subset = returned[returned["Return_Reason"] == reason].sort_values("Order_ID")
        eligible = subset[subset["_days"] <= window]
        ineligible = subset[subset["_days"] > window]
        take_e = eligible.sample(n=min(eligible_per, len(eligible)), random_state=SAMPLE_SEED)
        take_i = ineligible.sample(
            n=min(ineligible_per, len(ineligible)), random_state=SAMPLE_SEED
        )
        # Backfill if either pool is short
        taken_ids = set(take_e["Order_ID"]) | set(take_i["Order_ID"])
        need = per_reason - len(take_e) - len(take_i)
        if need > 0:
            rest = subset[~subset["Order_ID"].isin(taken_ids)]
            take_rest = rest.sample(n=min(need, len(rest)), random_state=SAMPLE_SEED)
            samples.append(pd.concat([take_e, take_i, take_rest]))
        else:
            samples.append(pd.concat([take_e, take_i]))
    sample = pd.concat(samples).sort_values("Order_ID").reset_index(drop=True)

    reason_counters: dict[str, int] = {}
    rows = []
    for idx, src in sample.iterrows():
        order_id = src["Order_ID"]
        product_id = map_product_id(src["Product_Category"], order_id)
        customer_reason = assign_customer_reason(src["Return_Reason"], order_id)
        days = float(src["Days_to_Return"]) if pd.notna(src["Days_to_Return"]) else None
        policy_eligible = bool(days is not None and days <= window)
        counter = reason_counters.get(customer_reason, 0)
        reason_counters[customer_reason] = counter + 1
        scenario = scenario_for_row(customer_reason, policy_eligible, counter)

        decision = decide(
            reason=CustomerReason(customer_reason),
            similarity=float(scenario["catalog_match_score"]),
            damage=float(scenario["damage_score"]),
            policy_eligible=policy_eligible,
            match_threshold=MATCH_THRESHOLD,
            damage_threshold=DAMAGE_THRESHOLD,
        )

        rows.append(
            {
                "return_id": f"RET-{idx + 1:04d}",
                "order_id": order_id,
                "product_id": product_id,
                "source_product_id": src["Product_ID"],
                "seller_id": seller_by_product[product_id],
                "product_category": src["Product_Category"],
                "price": float(src["Product_Price"]),
                "quantity": int(src["Order_Quantity"]),
                "payment_method": src["Payment_Method"],
                "shipping_method": src["Shipping_Method"],
                "discount": float(src["Discount_Applied"]),
                "return_status": src["Return_Status"],
                "source_return_reason": src["Return_Reason"],
                "customer_reason": customer_reason,
                "customer_note": customer_note(customer_reason, scenario["scenario_bucket"]),
                "order_date": src["Order_Date"],
                "return_date": src["Return_Date"],
                "days_to_return": days,
                "policy_eligible": policy_eligible,
                "evidence_image": scenario["evidence_image"],
                "catalog_match_score": scenario["catalog_match_score"],
                "damage_score": scenario["damage_score"],
                "expected_resolution": decision.verdict.value,
                "expected_responsibility": RESPONSIBILITY[decision.verdict.value],
                "expected_rule_id": decision.rule_id,
                "human_review_required": decision.verdict.value
                in {"needs_review", "fraud_review"},
                "scenario_bucket": scenario["scenario_bucket"],
            }
        )
    return pd.DataFrame(rows)


def build_expected_cases(products: pd.DataFrame) -> pd.DataFrame:
    seller_by_product = dict(zip(products["product_id"], products["seller_id"]))
    rows = []
    for g in GOLD_CASES:
        decision = decide(
            reason=CustomerReason(g["customer_reason"]),
            similarity=float(g["catalog_match_score"]),
            damage=float(g["damage_score"]),
            policy_eligible=bool(g["policy_eligible"]),
            match_threshold=MATCH_THRESHOLD,
            damage_threshold=DAMAGE_THRESHOLD,
        )
        rows.append(
            {
                "case_id": g["case_id"],
                "product_id": g["product_id"],
                "seller_id": seller_by_product[g["product_id"]],
                "customer_reason": g["customer_reason"],
                "evidence_image": g["evidence_image"],
                "catalog_match_score": g["catalog_match_score"],
                "damage_score": g["damage_score"],
                "policy_eligible": g["policy_eligible"],
                "expected_issue": g["expected_issue"],
                "expected_resolution": decision.verdict.value,
                "expected_responsibility": RESPONSIBILITY[decision.verdict.value],
                "human_review_required": decision.verdict.value
                in {"needs_review", "fraud_review"},
                "expected_rule_id": decision.rule_id,
                "scenario_family": g["scenario_family"],
            }
        )
    return pd.DataFrame(rows)


def assert_raw_untouched(before_hash: str) -> None:
    after = hashlib.sha256(RAW_CSV.read_bytes()).hexdigest()
    if after != before_hash:
        raise RuntimeError("Raw CSV was modified — aborting.")


def main() -> None:
    if not RAW_CSV.exists():
        raise SystemExit(
            f"Missing {RAW_CSV}. Copy the Kaggle file there once and do not modify it."
        )

    raw_hash = hashlib.sha256(RAW_CSV.read_bytes()).hexdigest()
    print(f"Raw CSV sha256: {raw_hash}")

    df = pd.read_csv(RAW_CSV)
    inspect_raw(df)

    products = load_products()
    policy = load_policy()

    print("\n=== Generating catalog + evidence placeholders ===")
    generate_catalog_images(products)
    generate_evidence_images(products)
    print(f"Catalog images -> {CATALOG_IMAGES}")
    print(f"Evidence fixtures -> {EVIDENCE_DIR} ({len(EVIDENCE_FIXTURES)} named fixtures)")

    print("\n=== Building processed return_cases.csv ===")
    cases = build_return_cases(df, products, policy)
    PROCESSED_CSV.parent.mkdir(parents=True, exist_ok=True)
    cases.to_csv(PROCESSED_CSV, index=False)
    print(f"Wrote {len(cases)} rows -> {PROCESSED_CSV}")
    print(cases["customer_reason"].value_counts().to_string())
    print(cases["expected_resolution"].value_counts().to_string())

    print("\n=== Building evaluation/expected_cases.csv ===")
    expected = build_expected_cases(products)
    EXPECTED_CSV.parent.mkdir(parents=True, exist_ok=True)
    expected.to_csv(EXPECTED_CSV, index=False)
    print(f"Wrote {len(expected)} gold cases -> {EXPECTED_CSV}")

    assert_raw_untouched(raw_hash)
    print("\nRaw CSV unchanged. Dataset build complete.")


if __name__ == "__main__":
    main()
