"""
Brand and label approval intelligence.

This uses the supplied brand master and 2025-26 label approval files to produce
an inspection-ready product compliance watchlist. It is not a seizure match
engine until official seizure/product scan records are connected.
"""
import logging
import re
from pathlib import Path

import pandas as pd

logger = logging.getLogger(__name__)
PROCESSED_DIR = Path(__file__).parents[3] / "data" / "processed"


def _norm_name(value) -> str:
    text = str(value or "").upper()
    text = re.sub(r"[^A-Z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _size_ml(value) -> int | None:
    match = re.search(r"\d+", str(value or ""))
    return int(match.group(0)) if match else None


def build_product_compliance(brands: pd.DataFrame, labels: pd.DataFrame) -> dict[str, pd.DataFrame]:
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    brands = brands.copy()
    labels = labels.copy()

    for col in ["brand_name", "category", "brand_type", "supplier_code", "main_distillery", "supplier_type"]:
        if col not in brands.columns:
            brands[col] = ""
    for col in ["brand_name", "label_type", "label_category", "application_no", "main_distillery", "approval_date"]:
        if col not in labels.columns:
            labels[col] = ""

    labels[["brand_name", "application_no", "label_type", "label_category", "approval_date", "main_distillery"]] = (
        labels[["brand_name", "application_no", "label_type", "label_category", "approval_date", "main_distillery"]].ffill()
    )

    brands["brand_key"] = brands["brand_name"].apply(_norm_name)
    brands["size_ml"] = brands["size"].apply(_size_ml) if "size" in brands.columns else pd.NA
    labels["brand_key"] = labels["brand_name"].apply(_norm_name)
    labels["size_ml"] = labels["size"].apply(_size_ml) if "size" in labels.columns else pd.NA
    brands["size_ml"] = pd.to_numeric(brands["size_ml"], errors="coerce").astype("Int64")
    labels["size_ml"] = pd.to_numeric(labels["size_ml"], errors="coerce").astype("Int64")

    label_keys = labels[["brand_key", "size_ml", "application_no", "approval_date", "label_type", "label_category"]].drop_duplicates()
    merged = brands.merge(label_keys, on=["brand_key", "size_ml"], how="left")

    merged["approval_status"] = merged["application_no"].notna().map({True: "Matched approval", False: "Approval not found"})
    merged["product_risk_score"] = 0
    merged.loc[merged["approval_status"] == "Approval not found", "product_risk_score"] += 60
    merged.loc[merged["supplier_type"].astype(str).str.contains("Non", case=False, na=False), "product_risk_score"] += 10
    merged.loc[merged["brand_type"].astype(str).str.contains("SPIRIT|LIQUOR", case=False, na=False), "product_risk_score"] += 10
    merged["product_risk_score"] = merged["product_risk_score"].clip(0, 100)
    merged["risk_band"] = pd.cut(
        merged["product_risk_score"],
        bins=[-1, 39, 69, 84, 100],
        labels=["Low", "Medium", "High", "Critical"],
    ).astype(str)
    merged["recommended_action"] = merged["approval_status"].map(
        {
            "Matched approval": "Routine product verification",
            "Approval not found": "Verify label approval before accepting product as compliant",
        }
    )
    merged["source_status"] = "brand_label_master_match_pending_seizure_scan"

    approved_not_in_brand = labels[~labels["brand_key"].isin(set(brands["brand_key"]))].copy()
    approved_not_in_brand["exception_type"] = "Approved label not found in brand master"
    approved_not_in_brand["source_status"] = "label_master_exception"

    product_cols = [
        "product_code", "brand_code", "brand_name", "size_ml", "category", "brand_type",
        "supplier_code", "main_distillery", "distillery", "supplier_type", "final_mrp", "mrp",
        "application_no", "approval_date", "label_type", "label_category",
        "approval_status", "product_risk_score", "risk_band", "recommended_action", "source_status",
    ]
    product_cols = [c for c in product_cols if c in merged.columns]
    compliance = merged[product_cols].sort_values(["product_risk_score", "brand_name"], ascending=[False, True])

    compliance.to_csv(PROCESSED_DIR / "product_compliance.csv", index=False)
    approved_not_in_brand.to_csv(PROCESSED_DIR / "label_master_exceptions.csv", index=False)
    logger.info(
        "Product compliance built: %d products | %d without matched label approval | %d label-master exceptions",
        len(compliance),
        int((compliance["approval_status"] == "Approval not found").sum()),
        len(approved_not_in_brand),
    )
    return {"product_compliance": compliance, "label_master_exceptions": approved_not_in_brand}
