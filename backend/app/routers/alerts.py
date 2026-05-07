from fastapi import APIRouter, HTTPException, Query
from backend.app.db import database

router = APIRouter(prefix="/api/v1/alerts", tags=["alerts"])


def _clean(value, fallback="Pending"):
    if value is None:
        return fallback
    text = str(value)
    if text.lower() in {"nan", "nat", "none", ""}:
        return fallback
    return value


def _case_lookup() -> dict:
    cases = database.get_case_intelligence()
    if cases is None or cases.empty or "case_id" not in cases.columns:
        return {}
    return {str(row.get("case_id")): row.to_dict() for _, row in cases.iterrows()}


def _plan_action(alert: dict, case: dict) -> str:
    risk_band = str(alert.get("risk_band", "")).lower()
    crime_type = str(case.get("crime_type") or alert.get("probable_activity") or "").upper()
    time_band = str(alert.get("time_band") or case.get("time_band") or "")

    if risk_band == "critical":
        base = "Immediate raid or surprise inspection"
    elif risk_band == "high":
        base = "Priority field check within 24 hours"
    else:
        base = "Scheduled verification and watchlist monitoring"

    if "GANJA" in crime_type or "NDPL" in crime_type:
        return f"{base}; alert check-post team and verify route movement"
    if "SPURIOUS" in crime_type:
        return f"{base}; collect product samples and verify label approvals"
    if "ID_LIQUOR" in crime_type or "ID LIQUOR" in crime_type:
        return f"{base}; inspect storage points and nearby brewing pockets"
    if time_band.lower() in {"night", "late night"}:
        return f"{base}; deploy night patrol on linked route"
    return base


@router.get("/raid-plan")
def raid_plan(
    district: str | None = None,
    station: str | None = None,
    limit: int = Query(default=75, le=200),
):
    """
    Station-ready daily raid plan built from top alerts plus case intelligence.

    This is intentionally separate from the raw alert queue: it converts risk
    signals into an operational inspection/raid plan with evidence and routing.
    """
    alerts = database.get_alerts_today()
    cases_by_id = _case_lookup()
    rows = []

    for alert in alerts:
        case = cases_by_id.get(str(alert.get("linked_case_id")), {})
        row_district = _clean(alert.get("district") or case.get("district"), "")
        row_station = _clean(case.get("station_name"), "Station pending")
        if district and district.lower() not in str(row_district).lower():
            continue
        if station and station.lower() not in str(row_station).lower():
            continue

        evidence = alert.get("human_reasons") or []
        if not isinstance(evidence, list):
            evidence = [str(evidence)]

        rows.append(
            {
                "plan_id": f"PLAN-{alert.get('alert_id', 'NA')}",
                "alert_id": alert.get("alert_id"),
                "district": row_district,
                "station_id": _clean(case.get("station_id"), "Station pending"),
                "station_name": row_station,
                "entity_type": alert.get("entity_type", "Retailer"),
                "entity_id": alert.get("entity_id"),
                "vendor_name": alert.get("vendor_name"),
                "risk_score": round(float(alert.get("risk_score", 0) or 0), 1),
                "risk_band": alert.get("risk_band"),
                "expected_crime_type": _clean(case.get("crime_type"), "Violation risk"),
                "probable_activity": alert.get("probable_activity"),
                "recommended_action": _plan_action(alert, case),
                "route_id": alert.get("route_id") or case.get("route_id"),
                "route_name": alert.get("route_name") or case.get("route_name"),
                "checkpost_name": alert.get("checkpost_name") or case.get("checkpost_name"),
                "storage_point_id": alert.get("storage_point_id") or case.get("storage_point_id"),
                "storage_type": _clean(case.get("storage_type"), "Storage pending"),
                "time_band": alert.get("time_band") or case.get("time_band"),
                "modus_operandi": alert.get("modus_operandi") or case.get("modus_operandi"),
                "linked_case_id": alert.get("linked_case_id"),
                "linked_offender_id": alert.get("linked_offender_id") or case.get("offender_id"),
                "linked_offender_name": _clean(case.get("offender_name"), "Offender pending"),
                "linked_family_id": alert.get("linked_family_id") or case.get("family_id"),
                "linked_kingpin_id": alert.get("linked_kingpin_id") or case.get("kingpin_id"),
                "evidence": evidence[:6],
                "confidence": round(float(alert.get("confidence", 0) or 0), 2),
                "source_status": alert.get("source_status") or case.get("source_status"),
            }
        )

    rows = sorted(rows, key=lambda item: item.get("risk_score", 0), reverse=True)[:limit]
    for index, row in enumerate(rows, start=1):
        row["priority_rank"] = index

    station_summary = {}
    for row in rows:
        key = f"{row['district']}::{row['station_name']}"
        current = station_summary.setdefault(
            key,
            {
                "district": row["district"],
                "station_name": row["station_name"],
                "plan_count": 0,
                "critical_count": 0,
                "top_risk_score": 0,
            },
        )
        current["plan_count"] += 1
        current["critical_count"] += 1 if row.get("risk_band") == "Critical" else 0
        current["top_risk_score"] = max(current["top_risk_score"], row.get("risk_score", 0))

    from datetime import date as _date
    generated_date = next((a.get("generated_date") for a in alerts if a.get("generated_date")), _date.today().isoformat())

    return {
        "generated_date": generated_date,
        "plan_count": len(rows),
        "plans": rows,
        "station_summary": sorted(
            station_summary.values(),
            key=lambda item: (item["critical_count"], item["top_risk_score"]),
            reverse=True,
        ),
        "note": "Official FIR/person/vehicle/check-post masters can replace aggregate-derived fields without changing this API.",
    }


@router.get("/today")
def alerts_today(
    risk_band: str = Query(default=None),
    district: str = Query(default=None),
    limit: int = Query(default=50, le=200),
):
    alerts = database.get_alerts_today()
    if risk_band:
        alerts = [a for a in alerts if a.get("risk_band", "").lower() == risk_band.lower()]
    if district:
        alerts = [a for a in alerts if district.lower() in a.get("district", "").lower()]
    return sorted(alerts, key=lambda x: x.get("risk_score", 0), reverse=True)[:limit]


@router.get("/{alert_id}")
def alert_detail(alert_id: str):
    alerts = database.get_alerts_today()
    for a in alerts:
        if a["alert_id"] == alert_id:
            return a
    raise HTTPException(404, f"Alert {alert_id} not found")
