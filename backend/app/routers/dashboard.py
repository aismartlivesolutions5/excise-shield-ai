import ast
import json
from datetime import date
from pathlib import Path

import pandas as pd
from fastapi import APIRouter
from backend.app.db import database
from backend.app.models.schemas import OverviewKPI
from backend.app.services.official_sources import TARGET_STATION_COUNT, official_source_registry

router = APIRouter(prefix="/api/v1/dashboard", tags=["dashboard"])
REPORT_PATH = Path(__file__).parents[3] / "artifacts" / "reports" / "validation_report.json"


def _safe(value, fallback="Pending"):
    if value is None:
        return fallback
    text = str(value)
    if text.lower() in {"nan", "nat", "none", ""}:
        return fallback
    return value


def _safe_reason_codes(value) -> list[str]:
    if isinstance(value, list):
        return value
    if isinstance(value, str) and value.startswith("["):
        try:
            return [str(item) for item in ast.literal_eval(value)]
        except (SyntaxError, ValueError):
            return [value]
    return [str(value)] if value else []


def _validation_snapshot() -> dict:
    if not REPORT_PATH.exists():
        return {
            "top_k_targeting_precision": None,
            "global_hotspot_accuracy": None,
            "confirmed_prediction_accuracy": "not_available_without_labelled_FIR_or_pilot_outcomes",
        }
    with open(REPORT_PATH) as f:
        report = json.load(f)
    alignment = report.get("poc_success_alignment", {})
    return {
        "top_k_targeting_precision": alignment.get("top_k_targeting_precision"),
        "top_k_model": alignment.get("top_k_model"),
        "global_hotspot_accuracy": alignment.get("global_hotspot_accuracy"),
        "global_accuracy_model": alignment.get("global_accuracy_model"),
        "confirmed_prediction_accuracy": alignment.get(
            "confirmed_prediction_accuracy",
            "not_available_without_labelled_FIR_or_pilot_outcomes",
        ),
    }


@router.get("/overview", response_model=OverviewKPI)
def overview():
    risk = database.get_risk_scores()
    dist = database.get_district_risk()
    hotspots = database.get_crime_hotspots()
    alerts = database.get_alerts_today()

    total_retailers = int(len(risk)) if risk is not None else 0
    anomalous = int((risk["is_anomaly"].sum()) if risk is not None and "is_anomaly" in risk.columns else 0)
    critical = int((risk["risk_band"] == "Critical").sum()) if risk is not None else 0
    high_dist = int((dist["risk_band"].isin(["High", "Critical"])).sum()) if dist is not None else 0

    top_crime = "Unknown"
    top_trend = "Unknown"
    if hotspots is not None and not hotspots.empty:
        top = hotspots.sort_values("hotspot_score", ascending=False).iloc[0]
        top_crime = str(top["crime_type"])
        top_trend = str(top["trend_direction"])

    return OverviewKPI(
        total_retailers=total_retailers,
        anomalous_outlets=anomalous,
        critical_alerts=critical,
        high_risk_districts=high_dist,
        top_crime_type=top_crime,
        top_crime_trend=top_trend,
        generated_date=date.today().isoformat(),
    )


@router.get("/daily-briefing")
def daily_briefing():
    """
    Officer morning briefing: where to inspect today and which shops need action.

    This is the live dashboard contract. In the PoC it reads the latest generated
    daily batch outputs; in production the same response should be backed by the
    department's real-time case, inspection, and field-feedback feeds.
    """
    alerts = sorted(database.get_alerts_today(), key=lambda row: row.get("risk_score", 0), reverse=True)
    risk = database.get_risk_scores()
    stations = database.get_station_watchlist()
    routes = database.get_route_watchlist()
    station_master = database.get_station_master()

    top_locations = []
    if stations is not None and not stations.empty:
        for _, row in stations.sort_values("station_risk_score", ascending=False).head(10).iterrows():
            top_locations.append(
                {
                    "location": _safe(row.get("station_name")),
                    "location_type": "Excise station zone",
                    "district": _safe(row.get("district")),
                    "risk_score": round(float(row.get("station_risk_score", 0) or 0), 1),
                    "risk_band": _safe(row.get("risk_band"), "High"),
                    "probable_activity": _safe(row.get("top_crime_type"), "Violation risk"),
                    "reason": f"{int(row.get('case_count', 0) or 0)} linked cases, {int(row.get('linked_offenders', 0) or 0)} linked offenders",
                    "source_status": _safe(row.get("source_status"), "derived_from_official_aggregate_data_pending_fir_integration"),
                }
            )
    elif risk is not None and not risk.empty:
        grouped = (
            risk.groupby("district")
            .agg(risk_score=("risk_score", "mean"), critical_count=("risk_band", lambda s: int((s == "Critical").sum())))
            .reset_index()
            .sort_values(["critical_count", "risk_score"], ascending=False)
            .head(10)
        )
        for _, row in grouped.iterrows():
            top_locations.append(
                {
                    "location": row["district"],
                    "location_type": "District",
                    "district": row["district"],
                    "risk_score": round(float(row["risk_score"]), 1),
                    "risk_band": "High" if row["critical_count"] else "Medium",
                    "probable_activity": "Licensed-outlet anomaly cluster",
                    "reason": f"{int(row['critical_count'])} critical outlets in district risk register",
                    "source_status": "retailer_sales_anomaly_batch",
                }
            )

    alert_by_vendor = {str(row.get("entity_id")): row for row in alerts}
    urgent_shops = []
    if risk is not None and not risk.empty:
        shop_rows = risk[risk["risk_band"].isin(["Critical", "High"])].sort_values("risk_score", ascending=False).head(5)
        for _, row in shop_rows.iterrows():
            alert = alert_by_vendor.get(str(row.get("vendor_code")), {})
            urgent_shops.append(
                {
                    "vendor_code": str(row.get("vendor_code")),
                    "vendor_name": _safe(row.get("vendor_name"), _safe(alert.get("vendor_name"))),
                    "district": _safe(row.get("district")),
                    "circle": _safe(row.get("circle")),
                    "risk_score": round(float(row.get("risk_score", 0) or 0), 1),
                    "risk_band": _safe(row.get("risk_band"), "High"),
                    "probable_activity": _safe(alert.get("probable_activity"), "Sales anomaly or compliance risk"),
                    "recommended_action": _safe(row.get("recommended_action"), _safe(alert.get("recommended_action"), "Urgent inspection")),
                    "evidence": alert.get("human_reasons") or _safe_reason_codes(row.get("reason_codes")),
                    "linked_route": _safe(alert.get("route_name"), "Route pending"),
                    "source_status": _safe(alert.get("source_status"), "retailer_sales_anomaly_batch"),
                }
            )

    route_warnings = []
    if routes is not None and not routes.empty:
        for _, row in routes.sort_values("route_risk_score", ascending=False).head(5).iterrows():
            route_warnings.append(
                {
                    "route_id": _safe(row.get("route_id")),
                    "route_name": _safe(row.get("route_name")),
                    "risk_score": round(float(row.get("route_risk_score", 0) or 0), 1),
                    "risk_band": _safe(row.get("risk_band"), "High"),
                    "probable_activity": _safe(row.get("top_crime_type"), "Route movement risk"),
                    "recommended_action": _safe(row.get("recommended_action"), "Route surveillance"),
                    "source_status": _safe(row.get("source_status"), "derived_from_official_aggregate_data_pending_fir_integration"),
                }
            )

    return {
        "generated_date": date.today().isoformat(),
        "briefing_title": "Today: Daily Enforcement Risk Briefing",
        "top_locations": top_locations,
        "urgent_shops": urgent_shops,
        "route_warnings": route_warnings,
        "model_validation": _validation_snapshot(),
        "station_coverage": {
            "represented_stations": int(len(stations)) if stations is not None and not stations.empty else 0,
            "station_master_rows": int(len(station_master)) if station_master is not None and not station_master.empty else 0,
            "target_excise_stations": TARGET_STATION_COUNT,
            "coverage_status": "208_station_scaffold_ready" if station_master is not None and len(station_master) >= TARGET_STATION_COUNT else "official_station_master_pending",
        },
        "official_source_registry": official_source_registry(),
        "live_status": "realtime_ingest_ready_daily_scoring_current",
        "live_data_note": "Latest generated daily scoring outputs are live for the dashboard. Official FIR/inspection event ingestion is available through /api/v1/ingest/enforcement-event; scoring recalibration runs through the daily pipeline or pilot feedback learning.",
    }


@router.get("/live-briefing")
def live_briefing():
    """Realtime-ready briefing alias for polling clients and command center screens."""
    briefing = daily_briefing()
    briefing["refresh_mode"] = "polling_or_event_ingest"
    briefing["recommended_refresh_seconds"] = 60
    return briefing


@router.get("/live-status")
def live_status():
    stations = database.get_station_master()
    cases = database.get_case_intelligence()
    return {
        "generated_date": date.today().isoformat(),
        "status": "ready_for_official_streams",
        "station_master_rows": int(len(stations)) if stations is not None and not stations.empty else 0,
        "target_excise_stations": TARGET_STATION_COUNT,
        "case_rows": int(len(cases)) if cases is not None and not cases.empty else 0,
        "official_source_registry": official_source_registry(),
        "ingest_endpoint": "/api/v1/ingest/enforcement-event",
        "note": "True streaming depends on official FIR, inspection, seizure, and field-feedback feeds. The backend now exposes the ingestion contract and polling briefing endpoint.",
    }
