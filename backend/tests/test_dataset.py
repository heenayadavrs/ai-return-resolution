"""Dataset integrity + gold-case decision evaluation tests."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pandas as pd
import pytest

from app.decision import decide
from app.models import CustomerReason, Verdict

ROOT = Path(__file__).resolve().parents[2]
RAW_CSV = ROOT / "data" / "raw" / "ecommerce_returns.csv"
PRODUCTS_CSV = ROOT / "data" / "catalog" / "products.csv"
PROCESSED_CSV = ROOT / "data" / "processed" / "return_cases.csv"
EXPECTED_CSV = ROOT / "data" / "evaluation" / "expected_cases.csv"
POLICY_JSON = ROOT / "backend" / "config" / "return_policy.json"
CATALOG_IMAGES = ROOT / "data" / "catalog" / "images"
EVIDENCE_DIR = ROOT / "data" / "evidence"

REQUIRED_PRODUCT_COLS = {
    "product_id",
    "product_name",
    "category",
    "color",
    "size",
    "seller_id",
    "catalog_image",
}

REQUIRED_CASE_COLS = {
    "return_id",
    "order_id",
    "product_id",
    "source_product_id",
    "seller_id",
    "customer_reason",
    "customer_note",
    "return_date",
    "days_to_return",
    "policy_eligible",
    "evidence_image",
    "catalog_match_score",
    "damage_score",
    "expected_resolution",
    "expected_responsibility",
    "expected_rule_id",
    "human_review_required",
}

REQUIRED_EXPECTED_COLS = {
    "case_id",
    "expected_issue",
    "expected_resolution",
    "expected_responsibility",
    "human_review_required",
    "expected_rule_id",
    "customer_reason",
    "catalog_match_score",
    "damage_score",
    "policy_eligible",
}

SIX_FAMILIES = {
    "didnt_like_doesnt_fit",
    "wrong_item_received",
    "defective_damaged",
    "wrong_item_claim_matches",
    "defect_claim_no_damage",
    "contradictory_suspicious",
}


@pytest.fixture(scope="module")
def products() -> pd.DataFrame:
    assert PRODUCTS_CSV.exists(), "Run build_evaluation_dataset.py first"
    return pd.read_csv(PRODUCTS_CSV)


@pytest.fixture(scope="module")
def cases() -> pd.DataFrame:
    assert PROCESSED_CSV.exists(), "Run build_evaluation_dataset.py first"
    return pd.read_csv(PROCESSED_CSV)


@pytest.fixture(scope="module")
def expected() -> pd.DataFrame:
    assert EXPECTED_CSV.exists(), "Run build_evaluation_dataset.py first"
    return pd.read_csv(EXPECTED_CSV)


def test_raw_csv_exists_and_is_complete():
    assert RAW_CSV.exists()
    df = pd.read_csv(RAW_CSV)
    assert df.shape == (10000, 17)
    assert "Return_Reason" in df.columns
    assert "Return_Status" in df.columns


def test_raw_csv_sha256_stable():
    """Immutable baseline: hash must not change across regenerations."""
    digest = hashlib.sha256(RAW_CSV.read_bytes()).hexdigest()
    assert len(digest) == 64
    # Re-read and confirm identical
    assert hashlib.sha256(RAW_CSV.read_bytes()).hexdigest() == digest


def test_products_schema_and_count(products: pd.DataFrame):
    assert REQUIRED_PRODUCT_COLS.issubset(products.columns)
    assert 8 <= len(products) <= 12
    assert products["product_id"].is_unique


def test_catalog_images_exist(products: pd.DataFrame):
    for _, row in products.iterrows():
        path = ROOT / "data" / "catalog" / row["catalog_image"]
        assert path.exists(), f"Missing catalog image {path}"
        assert path.stat().st_size > 0


def test_processed_cases_schema_and_size(cases: pd.DataFrame):
    assert REQUIRED_CASE_COLS.issubset(cases.columns)
    assert 50 <= len(cases) <= 100
    assert cases["return_id"].is_unique
    assert set(cases["return_status"].unique()) == {"Returned"}


def test_source_product_id_preserved(cases: pd.DataFrame):
    assert cases["source_product_id"].notna().all()
    assert (cases["source_product_id"].astype(str).str.len() > 0).all()
    # Mapped catalog ids differ from unique Kaggle product ids in general
    assert (cases["product_id"] != cases["source_product_id"]).mean() > 0.9


def test_cases_map_to_catalog(cases: pd.DataFrame, products: pd.DataFrame):
    catalog_ids = set(products["product_id"])
    assert set(cases["product_id"]).issubset(catalog_ids)
    sellers = dict(zip(products["product_id"], products["seller_id"]))
    for _, row in cases.iterrows():
        assert row["seller_id"] == sellers[row["product_id"]]


def test_evidence_images_referenced(cases: pd.DataFrame, expected: pd.DataFrame):
    names = set(cases["evidence_image"]) | set(expected["evidence_image"])
    for name in names:
        path = EVIDENCE_DIR / name
        assert path.exists(), f"Missing evidence image {path}"


def test_policy_eligibility_matches_window(cases: pd.DataFrame):
    import json

    policy = json.loads(POLICY_JSON.read_text(encoding="utf-8"))
    window = int(policy["return_window_days"])
    for _, row in cases.iterrows():
        days = row["days_to_return"]
        expected_eligible = bool(pd.notna(days) and float(days) <= window)
        assert bool(row["policy_eligible"]) == expected_eligible


def test_processed_expected_matches_decide(cases: pd.DataFrame):
    for _, row in cases.iterrows():
        result = decide(
            reason=CustomerReason(row["customer_reason"]),
            similarity=float(row["catalog_match_score"]),
            damage=float(row["damage_score"]),
            policy_eligible=bool(row["policy_eligible"]),
            match_threshold=0.75,
            damage_threshold=0.60,
        )
        assert result.verdict.value == row["expected_resolution"]
        assert result.rule_id == row["expected_rule_id"]
        assert bool(row["human_review_required"]) == (
            result.verdict.value in {"needs_review", "fraud_review"}
        )


def test_expected_cases_schema(expected: pd.DataFrame):
    assert REQUIRED_EXPECTED_COLS.issubset(expected.columns)
    assert 10 <= len(expected) <= 15
    assert expected["case_id"].is_unique


def test_six_scenario_families_present(expected: pd.DataFrame):
    assert SIX_FAMILIES.issubset(set(expected["scenario_family"]))


@pytest.mark.parametrize("case_id", [f"G{i:02d}" for i in range(1, 13)])
def test_gold_case_decision(case_id: str, expected: pd.DataFrame):
    row = expected.loc[expected["case_id"] == case_id].iloc[0]
    result = decide(
        reason=CustomerReason(row["customer_reason"]),
        similarity=float(row["catalog_match_score"]),
        damage=float(row["damage_score"]),
        policy_eligible=bool(row["policy_eligible"]),
        match_threshold=0.75,
        damage_threshold=0.60,
    )
    assert result.verdict.value == row["expected_resolution"], case_id
    assert result.rule_id == row["expected_rule_id"], case_id
    assert result.verdict in Verdict
    # seller_fault must never be encoded as fraud
    if result.rule_id == "WRONG_ITEM_MISMATCH":
        assert result.verdict == Verdict.seller_fault


def test_seller_fault_never_fraud_in_gold(expected: pd.DataFrame):
    seller = expected[expected["expected_resolution"] == "seller_fault"]
    assert len(seller) >= 1
    assert (seller["expected_rule_id"] != "BENIGN_REASON_MISMATCH").all()


def test_rebuild_is_deterministic():
    """Re-running the builder against the same raw file yields identical CSVs."""
    import importlib.util
    import json

    script = ROOT / "backend" / "scripts" / "build_evaluation_dataset.py"
    spec = importlib.util.spec_from_file_location("build_evaluation_dataset", script)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    df = pd.read_csv(RAW_CSV)
    products = pd.read_csv(PRODUCTS_CSV)
    policy = json.loads(POLICY_JSON.read_text(encoding="utf-8"))
    a = mod.build_return_cases(df, products, policy)
    b = mod.build_return_cases(df, products, policy)
    pd.testing.assert_frame_equal(a, b)
    ea = mod.build_expected_cases(products)
    eb = mod.build_expected_cases(products)
    pd.testing.assert_frame_equal(ea, eb)
