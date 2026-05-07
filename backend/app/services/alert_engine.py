"""
Alert engine: generates daily ranked enforcement alerts.
"""
import json
import logging
import uuid
from datetime import date
from pathlib import Path
import pandas as pd

logger = logging.getLogger(__name__)
DEMO_DIR = Path(__file__).parents[3] / "data" / "demo"
DEMO_DIR.mkdir(parents=True, exist_ok=True)

PROBABLE_ACTIVITY = {
    "SALES_ABNORMAL_HIGH": "Suspicious sales volume above district baseline",
    "SALES_VOLUME_HIGH": "Exceptionally high sales volume vs peer vendors",
    "REPEAT_SALES_SPIKE": "Repeated abnormal sales surges indicating illicit supply",
    "BORDER_ROUTE_RISK": "Near high-risk NDPL/ganja smuggling corridor",
    "SEIZURE_SEVERITY_HIGH": "Area overlap with high-severity crime category",
    "GANJA_OVERLAP_AREA": "Ganja enforcement hotspot overlap",
    "RECENT_INCIDENT_SPIKE": "State crime cases rising — local spillover risk",
    "HIGH_CV_SALES": "Irregular sales pattern suggesting off-records activity",
    "SALES_GAP_THEN_SPIKE": "Suspicious sales gap followed by sudden spike",
    "LOW_COMPLIANCE_DISTRICT": "District has high density of anomalous outlets",
}


def _probable_activity(reason_codes: list) -> str:
    for code in reason_codes:
        if code in PROBABLE_ACTIVITY:
            return PROBABLE_ACTIVITY[code]
    return "Risk signal detected based on sales and crime trend analysis"


def generate_alerts(
    risk_scores: pd.DataFrame,
    retailers: pd.DataFrame,
    top_n: int = 100,
    case_intelligence: pd.DataFrame | None = None,
) -> list[dict]:
    """
    Generate today's ranked enforcement alerts from risk scores.
    Returns a list of alert dicts sorted by risk score descending.
    """
    df = risk_scores.copy()

    # Merge vendor metadata
    if "vendor_code" in retailers.columns:
        meta_cols = [c for c in ["vendor_code", "vendor_name", "district", "vendor_type",
                                  "lat", "lng", "depot_code"] if c in retailers.columns]
        meta = retailers[meta_cols].copy()
        df = df.merge(meta, on="vendor_code", how="left",
                      suffixes=("", "_r"))
        for col in ["district", "vendor_type", "lat", "lng"]:
            if f"{col}_r" in df.columns:
                df[col] = df[col].combine_first(df[f"{col}_r"])

    top = df.nlargest(top_n, "risk_score")
    case_lookup = {}
    if case_intelligence is not None and not case_intelligence.empty:
        ci = case_intelligence.copy()
        ci["vendor_code"] = ci["vendor_code"].astype(str)
        ci["case_date_sort"] = pd.to_datetime(ci.get("case_date"), errors="coerce")
        ci = ci.sort_values(["linked_vendor_risk", "case_date_sort"], ascending=[False, False])
        case_lookup = {
            str(row["vendor_code"]): row.to_dict()
            for _, row in ci.drop_duplicates("vendor_code", keep="first").iterrows()
        }

    alerts = []
    today = date.today().isoformat()
    for _, row in top.iterrows():
        reasons = row.get("reason_codes", [])
        if isinstance(reasons, str):
            try:
                import ast
                reasons = ast.literal_eval(reasons)
            except Exception:
                reasons = [reasons]

        vendor_code = str(row.get("vendor_code", "UNKNOWN"))
        linked_case = case_lookup.get(vendor_code, {})
        enriched_reasons = [PROBABLE_ACTIVITY.get(r, r) for r in reasons]
        if linked_case:
            enriched_reasons.extend([
                f"Linked offender profile: {linked_case.get('offender_id')}",
                f"Likely route: {linked_case.get('route_name')}",
                f"Likely modus operandi: {linked_case.get('modus_operandi')}",
            ])

        alert = {
            "alert_id": f"LW-{today[:4]}-{uuid.uuid4().hex[:6].upper()}",
            "alert_type": "Outlet Risk",
            "entity_type": "Retailer",
            "entity_id": vendor_code,
            "vendor_name": str(row.get("vendor_name", "Unknown"))[:80],
            "district": str(row.get("district", "Unknown")),
            "vendor_type": str(row.get("vendor_type", "Unknown")),
            "risk_score": float(row.get("risk_score", 0)),
            "risk_band": str(row.get("risk_band", "Low")),
            "probable_activity": _probable_activity(reasons),
            "recommended_action": str(row.get("recommended_action", "Monitor")),
            "reason_codes": reasons,
            "human_reasons": enriched_reasons,
            "linked_case_id": linked_case.get("case_id"),
            "linked_offender_id": linked_case.get("offender_id"),
            "linked_family_id": linked_case.get("family_id"),
            "linked_kingpin_id": linked_case.get("kingpin_id"),
            "route_id": linked_case.get("route_id"),
            "route_name": linked_case.get("route_name"),
            "checkpost_name": linked_case.get("checkpost_name"),
            "storage_point_id": linked_case.get("storage_point_id"),
            "time_band": linked_case.get("time_band"),
            "modus_operandi": linked_case.get("modus_operandi"),
            "source_status": linked_case.get("source_status", "official_sales_and_crime_risk"),
            "lat": float(row["lat"]) if pd.notna(row.get("lat")) else None,
            "lng": float(row["lng"]) if pd.notna(row.get("lng")) else None,
            "confidence": round(min(float(row.get("risk_score", 0)) / 100, 0.99), 2),
            "generated_date": today,
            "status": "open",
        }
        alerts.append(alert)

    out = DEMO_DIR / "alerts_today.json"
    with open(out, "w") as f:
        json.dump(alerts, f, indent=2, default=str)
    logger.info("Generated %d alerts, saved to %s", len(alerts), out)
    return alerts


def generate_district_alerts(district_risk: pd.DataFrame) -> list[dict]:
    """Generate district-level enforcement alerts."""
    alerts = []
    today = date.today().isoformat()
    for _, row in district_risk.nlargest(26, "risk_score").iterrows():
        alert = {
            "alert_id": f"DT-{today[:4]}-{uuid.uuid4().hex[:5].upper()}",
            "alert_type": "District Risk",
            "entity_type": "District",
            "entity_id": str(row.get("district", "Unknown")),
            "district": str(row.get("district", "Unknown")),
            "risk_score": float(row.get("risk_score", 0)),
            "risk_band": str(row.get("risk_band", "Low")),
            "anomaly_density": float(row.get("anomaly_density", 0)),
            "recommended_action": str(row.get("recommended_action", "Monitor")),
            "generated_date": today,
            "status": "open",
        }
        alerts.append(alert)
    return alerts
