import ast
from pathlib import Path
from typing import Optional
import joblib
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
import pandas as pd
import numpy as np
from backend.app.db import database

MODEL_DIR = Path(__file__).parents[3] / "artifacts" / "models"

router = APIRouter(prefix="/api/v1/risk", tags=["risk"])


class OutletFeatures(BaseModel):
    mean_daily_bottles: float = 0.0
    std_daily_bottles: float = 0.0
    cv_bottles: float = 0.0
    z_score_district: float = 0.0
    spike_ratio: float = 1.0
    days_since_last_sale: float = 0.0
    zscore_volume: float = 0.0
    zscore_spike: float = 0.0
    anomaly_score: float = 0.0


_retailer_model = None
_retailer_scaler = None
_retailer_feature_cols = None


def _load_retailer_model():
    global _retailer_model, _retailer_scaler, _retailer_feature_cols
    if _retailer_model is None:
        mp = MODEL_DIR / "retailer_model.pkl"
        sp = MODEL_DIR / "retailer_scaler.pkl"
        fp = MODEL_DIR / "retailer_feature_cols.pkl"
        if not mp.exists():
            return False
        _retailer_model = joblib.load(mp)
        _retailer_scaler = joblib.load(sp) if sp.exists() else None
        _retailer_feature_cols = joblib.load(fp) if fp.exists() else None
    return True


@router.post("/score_outlet")
def score_outlet(features: OutletFeatures):
    """Score a single outlet using the trained ML retailer anomaly model."""
    if not _load_retailer_model():
        raise HTTPException(503, "Retailer ML model not trained yet — run scripts/train_models.py")

    feat_dict = features.model_dump()
    cols = _retailer_feature_cols or list(feat_dict.keys())
    row = pd.DataFrame([{c: feat_dict.get(c, 0.0) for c in cols}])

    if _retailer_scaler is not None:
        row_scaled = _retailer_scaler.transform(row)
    else:
        row_scaled = row.values

    prob = float(_retailer_model.predict_proba(row_scaled)[0][1])
    pred = int(_retailer_model.predict(row_scaled)[0])

    if prob >= 0.80:
        risk_band = "Critical"
    elif prob >= 0.60:
        risk_band = "High"
    elif prob >= 0.35:
        risk_band = "Medium"
    else:
        risk_band = "Low"

    return {
        "anomaly_probability": round(prob, 4),
        "is_anomaly": bool(pred),
        "risk_band": risk_band,
        "risk_score": round(prob * 100, 1),
        "model": "Retailer RF Classifier",
    }


def _safe_eval_list(x):
    if isinstance(x, list):
        return x
    if isinstance(x, str) and x.startswith("["):
        try:
            return ast.literal_eval(x)
        except Exception:
            return []
    return []


def _df_to_list(df: pd.DataFrame, limit: int) -> list[dict]:
    if df is None:
        return []
    df = df.head(limit).copy()
    for col in ["reason_codes", "districts", "routes", "checkposts", "crime_types", "storage_points"]:
        if col in df.columns:
            df[col] = df[col].apply(_safe_eval_list)
    return df.fillna("").to_dict(orient="records")


@router.get("/stations")
def station_risk(limit: int = Query(default=26, le=50)):
    df = database.get_district_risk()
    if df is None:
        return []
    return _df_to_list(df.sort_values("risk_score", ascending=False), limit)


@router.get("/outlets")
def outlet_risk(
    district: Optional[str] = None,
    risk_band: Optional[str] = None,
    limit: int = Query(default=100, le=500),
):
    df = database.get_risk_scores()
    if df is None:
        return []
    if district and "district" in df.columns:
        df = df[df["district"].astype(str).str.lower() == district.lower()]
    if risk_band and "risk_band" in df.columns:
        df = df[df["risk_band"].astype(str).str.lower() == risk_band.lower()]
    df = df.sort_values("risk_score", ascending=False)
    return _df_to_list(df, limit)


@router.get("/outlets/{vendor_code}")
def outlet_detail(vendor_code: str):
    df = database.get_risk_scores()
    if df is None:
        raise HTTPException(404, "Risk scores not available")
    row = df[df["vendor_code"].astype(str) == vendor_code]
    if row.empty:
        raise HTTPException(404, f"Vendor {vendor_code} not found")
    from backend.app.services.explanation_engine import explain_outlet
    return explain_outlet(row.iloc[0].to_dict())


@router.get("/hotspots")
def hotspots(limit: int = Query(default=20, le=50)):
    crime_hs = database.get_crime_hotspots()
    dist_hs = database.get_district_hotspots()
    clusters = database.get_spatial_clusters()
    return {
        "crime_hotspots": _df_to_list(crime_hs.sort_values("hotspot_score", ascending=False), limit) if crime_hs is not None else [],
        "district_hotspots": _df_to_list(dist_hs.sort_values("district_hotspot_score", ascending=False), limit) if dist_hs is not None else [],
        "spatial_clusters": _df_to_list(clusters, 50) if clusters is not None else [],
    }


@router.get("/routes")
def route_risk():
    """
    Route risk watchlist.
    Schema-ready — will be enriched when vehicle/route seizure data is available.
    Currently returns border district risk as route proxy.
    """
    routes = database.get_route_watchlist()
    if routes is not None and not routes.empty:
        return _df_to_list(routes.sort_values("route_risk_score", ascending=False), 50)

    from backend.app.services.risk_engine import BORDER_DISTRICTS
    dist = database.get_district_risk()
    if dist is None:
        return []
    border = dist[dist["district"].isin(BORDER_DISTRICTS)].sort_values("risk_score", ascending=False)
    result = []
    for _, row in border.iterrows():
        result.append({
            "district": row["district"],
            "route_risk_score": float(row["risk_score"]),
            "risk_band": row["risk_band"],
            "route_type": "Border/Sensitive Corridor",
            "dominant_risk": "NDPL / Ganja smuggling corridor",
            "recommended_action": row["recommended_action"],
            "note": "Route-level data pending FIR/vehicle seizure integration",
        })
    return result


@router.get("/checkposts")
def checkpost_risk(limit: int = Query(default=50, le=100)):
    df = database.get_checkpost_watchlist()
    if df is None:
        return []
    return _df_to_list(df.sort_values("checkpost_score", ascending=False), limit)


@router.get("/vehicles")
def vehicle_risk(limit: int = Query(default=50, le=100)):
    df = database.get_vehicle_watchlist()
    if df is None:
        return []
    return _df_to_list(df.sort_values("vehicle_risk_score", ascending=False), limit)


@router.get("/seizure-routes")
def seizure_route_events(limit: int = Query(default=100, le=500)):
    df = database.get_seizure_route_events()
    if df is None:
        return []
    return _df_to_list(df.sort_values("case_date", ascending=False), limit)


@router.get("/storage-points")
def storage_point_risk(limit: int = Query(default=50, le=100)):
    df = database.get_storage_point_watchlist()
    if df is None:
        return []
    return _df_to_list(df.sort_values("storage_score", ascending=False), limit)


@router.get("/cases")
def case_intelligence(
    district: Optional[str] = None,
    crime_type: Optional[str] = None,
    limit: int = Query(default=100, le=500),
):
    df = database.get_case_intelligence()
    if df is None:
        return []
    if district:
        df = df[df["district"].str.lower() == district.lower()]
    if crime_type:
        df = df[df["crime_type"].str.lower() == crime_type.lower()]
    df = df.sort_values(["linked_vendor_risk", "case_date"], ascending=[False, False])
    return _df_to_list(df, limit)
