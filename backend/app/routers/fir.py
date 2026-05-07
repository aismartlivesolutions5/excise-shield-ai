"""
FIR Intelligence & Seizure Routes API
"""
from typing import Optional
from fastapi import APIRouter, HTTPException, Query
from backend.app.db import database

router = APIRouter(prefix="/api/v1/fir", tags=["fir"])
seizure_router = APIRouter(prefix="/api/v1/seizures", tags=["seizures"])


def _safe_list(df, limit=100) -> list[dict]:
    if df is None or df.empty:
        return []
    return df.head(limit).fillna("").to_dict(orient="records")


# ── Person / FIR endpoints ────────────────────────────────────────────────────

@router.get("/persons")
def person_risk_list(
    risk_band: Optional[str] = None,
    district: Optional[str] = None,
    limit: int = Query(default=100, le=500),
):
    df = database.get_person_risk_profiles()
    if df is None:
        return []
    if risk_band:
        df = df[df["risk_band"].str.lower() == risk_band.lower()]
    if district:
        df = df[df["district"].str.lower().str.contains(district.lower())]
    return _safe_list(df.sort_values("person_risk_score", ascending=False), limit)


@router.get("/kingpins")
def kingpins(limit: int = Query(default=15, le=50)):
    network = database.get_fir_network()
    if not network:
        return []
    return network.get("kingpins", [])[:limit]


@router.get("/network")
def fir_network():
    """Graph node/edge data for FIR network visualization."""
    network = database.get_fir_network()
    if not network:
        raise HTTPException(404, "FIR network not built — run scripts/score_daily.py")
    return {
        "total_persons": network.get("total_persons", 0),
        "total_vendors_linked": network.get("total_vendors_linked", 0),
        "nodes": network.get("nodes", [])[:300],
        "edges": network.get("edges", [])[:600],
    }


@router.get("/records")
def fir_records(
    offense_type: Optional[str] = None,
    district: Optional[str] = None,
    is_repeat: Optional[bool] = None,
    limit: int = Query(default=100, le=500),
):
    df = database.get_fir_records()
    if df is None:
        return []
    if offense_type:
        df = df[df["offense_type"].str.upper() == offense_type.upper()]
    if district:
        df = df[df["district"].str.lower().str.contains(district.lower())]
    if is_repeat is not None:
        df = df[df["is_repeat_offender"] == is_repeat]
    df = df.sort_values("seized_value_inr", ascending=False)
    return _safe_list(df, limit)


@router.get("/nlp_summary")
def nlp_summary():
    """NLP analysis corpus stats and high-severity FIRs."""
    df = database.get_fir_nlp_analysis()
    if df is None:
        return {"status": "NLP analysis not run yet"}
    high_sev = df[df["is_high_severity_nlp"] == True] if "is_high_severity_nlp" in df.columns else df.head(0)
    return {
        "total_analyzed": len(df),
        "high_severity_count": len(high_sev),
        "avg_severity_score": round(float(df["nlp_severity_score"].mean()), 3) if "nlp_severity_score" in df.columns else 0,
        "high_severity_firs": _safe_list(high_sev.sort_values("nlp_severity_score", ascending=False), 20),
    }


# ── Seizure / Route endpoints ─────────────────────────────────────────────────

@seizure_router.get("/routes")
def route_risk(limit: int = Query(default=26, le=100)):
    df = database.get_route_risk()
    if df is None:
        return []
    return _safe_list(df.sort_values("route_risk_score", ascending=False), limit)


@seizure_router.get("/vehicles")
def vehicle_watchlist(
    repeat_only: bool = False,
    limit: int = Query(default=100, le=500),
):
    df = database.get_vehicle_risk()
    if df is None:
        return []
    if repeat_only:
        df = df[df["is_repeat_vehicle"] == True]
    return _safe_list(df.sort_values("vehicle_risk_score", ascending=False), limit)


@seizure_router.get("/records")
def seizure_records(
    district: Optional[str] = None,
    item_type: Optional[str] = None,
    limit: int = Query(default=100, le=500),
):
    df = database.get_seizure_records()
    if df is None:
        return []
    if district:
        df = df[df["district"].str.lower().str.contains(district.lower())]
    if item_type:
        df = df[df["item_seized"].str.upper() == item_type.upper()]
    df = df.sort_values("value_inr", ascending=False)
    return _safe_list(df, limit)
