from fastapi import APIRouter, HTTPException
from backend.app.db import database
from backend.app.services.explanation_engine import (
    explain_outlet,
    explain_district,
    explain_offender,
    explain_route,
)

router = APIRouter(prefix="/api/v1/explain", tags=["explain"])


@router.get("/{entity_type}/{entity_id}")
def explain(entity_type: str, entity_id: str):
    if entity_type.lower() == "retailer":
        df = database.get_risk_scores()
        if df is None:
            raise HTTPException(503, "Risk scores not ready")
        row = df[df["vendor_code"].astype(str) == entity_id]
        if row.empty:
            raise HTTPException(404, f"Retailer {entity_id} not found")
        return explain_outlet(row.iloc[0].to_dict())

    elif entity_type.lower() == "district":
        df = database.get_district_risk()
        if df is None:
            raise HTTPException(503, "District risk not ready")
        row = df[df["district"].str.lower() == entity_id.lower()]
        if row.empty:
            raise HTTPException(404, f"District {entity_id} not found")
        return explain_district(row.iloc[0].to_dict())

    elif entity_type.lower() == "offender":
        df = database.get_offender_profiles()
        if df is None:
            raise HTTPException(503, "Offender profiles not ready")
        row = df[df["offender_id"].astype(str) == entity_id]
        if row.empty:
            raise HTTPException(404, f"Offender {entity_id} not found")
        return explain_offender(row.iloc[0].to_dict())

    elif entity_type.lower() == "route":
        df = database.get_route_watchlist()
        if df is None:
            raise HTTPException(503, "Route watchlist not ready")
        row = df[df["route_id"].astype(str) == entity_id]
        if row.empty:
            raise HTTPException(404, f"Route {entity_id} not found")
        return explain_route(row.iloc[0].to_dict())

    raise HTTPException(400, f"Unknown entity type: {entity_type}")
