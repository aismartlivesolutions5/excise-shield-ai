from fastapi import APIRouter, Query

from backend.app.db import database

router = APIRouter(prefix="/api/v1/products", tags=["products"])


def _safe_records(df, limit: int):
    if df is None:
        return []
    return df.head(limit).fillna("").to_dict(orient="records")


@router.get("/compliance")
def product_compliance(
    approval_status: str | None = None,
    risk_band: str | None = None,
    limit: int = Query(default=100, le=500),
):
    df = database.get_product_compliance()
    if df is None:
        return []
    if approval_status:
        df = df[df["approval_status"].str.lower() == approval_status.lower()]
    if risk_band:
        df = df[df["risk_band"].str.lower() == risk_band.lower()]
    return _safe_records(df.sort_values("product_risk_score", ascending=False), limit)


@router.get("/summary")
def product_summary():
    products = database.get_product_compliance()
    exceptions = database.get_label_master_exceptions()
    if products is None:
        return {
            "products_scanned": 0,
            "approval_not_found": 0,
            "matched_approval": 0,
            "label_master_exceptions": 0,
            "source_status": "product_compliance_not_generated",
        }
    return {
        "products_scanned": int(len(products)),
        "approval_not_found": int((products["approval_status"] == "Approval not found").sum()),
        "matched_approval": int((products["approval_status"] == "Matched approval").sum()),
        "critical_or_high": int(products["risk_band"].isin(["Critical", "High"]).sum()),
        "label_master_exceptions": int(len(exceptions)) if exceptions is not None else 0,
        "source_status": "brand_label_master_match_pending_seizure_scan",
    }


@router.get("/label-exceptions")
def label_exceptions(limit: int = Query(default=100, le=500)):
    df = database.get_label_master_exceptions()
    return _safe_records(df, limit)
