"""
Explanation engine: human-readable explanations for every risk score.
"""
from typing import Any
import pandas as pd

REASON_EXPLANATIONS = {
    "SALES_ABNORMAL_HIGH": "This outlet's daily sales volume is unusually high compared to similar vendors in the same district, which may indicate off-channel supply.",
    "SALES_VOLUME_HIGH": "The outlet's total sales are significantly above peer vendors of the same type, suggesting possible illicit stock movement.",
    "REPEAT_SALES_SPIKE": "Repeated sharp spikes in sales volume have been detected, which is inconsistent with normal retail behaviour.",
    "HIGH_CV_SALES": "The outlet shows a highly irregular sales pattern with large day-to-day variation, a known indicator of under-the-counter activity.",
    "SALES_GAP_THEN_SPIKE": "A period of zero or very low sales was followed by a sudden sales surge, which often indicates stockpiling or illicit supply resumption.",
    "BORDER_ROUTE_RISK": "This outlet is located in a district known for non-duty-paid liquor or ganja smuggling corridors.",
    "RECENT_INCIDENT_SPIKE": "State-level excise crime cases (across ID, NDPL, spurious, ganja categories) have increased recently, indicating elevated regional enforcement risk.",
    "SEIZURE_SEVERITY_HIGH": "A high-severity crime category (spurious liquor, ganja, or NDPL) is trending upward in recent months.",
    "GANJA_OVERLAP_AREA": "Ganja-related enforcement activity is elevated in this area, and illicit liquor distribution networks often overlap with ganja operations.",
    "LOW_COMPLIANCE_DISTRICT": "A higher-than-average proportion of outlets in this district show anomalous sales patterns.",
    "HOTSPOT_NEARBY": "The outlet is in a district with an elevated crime hotspot score.",
    "NO_SALES_HISTORY": "This licensed outlet has no usable sales rows in the supplied sales files, so it remains visible for compliance verification instead of being dropped.",
}


def explain_outlet(row: dict) -> dict:
    """Return a structured explanation for a single outlet risk score."""
    reasons = row.get("reason_codes", [])
    if isinstance(reasons, str):
        try:
            import ast
            reasons = ast.literal_eval(reasons)
        except Exception:
            reasons = [reasons]

    factor_breakdown = []
    for code in reasons:
        factor_breakdown.append({
            "code": code,
            "explanation": REASON_EXPLANATIONS.get(code, code),
        })

    return {
        "entity_type": "Retailer",
        "entity_id": row.get("vendor_code", "Unknown"),
        "vendor_name": row.get("vendor_name", "Unknown"),
        "district": row.get("district", "Unknown"),
        "risk_score": row.get("risk_score", 0),
        "risk_band": row.get("risk_band", "Low"),
        "factor_breakdown": factor_breakdown,
        "raw_signals": {
            "anomaly_score": round(float(row.get("anomaly_score", 0)), 3),
            "spike_ratio": round(float(row.get("spike_ratio", 1)), 2),
            "z_score_district": round(float(row.get("z_score_district", 0)), 2),
            "cv_bottles": round(float(row.get("cv_bottles", 0)), 2),
            "days_since_last_sale": int(row.get("days_since_last_sale", 0)),
        },
        "recommended_action": row.get("recommended_action", "Monitor"),
        "audit_note": "Score computed using weighted rule engine + Isolation Forest anomaly detection. All signals are derived from official retailer sales data.",
    }


def explain_district(row: dict) -> dict:
    """Return explanation for a district risk score."""
    return {
        "entity_type": "District",
        "entity_id": row.get("district", "Unknown"),
        "risk_score": row.get("risk_score", 0),
        "risk_band": row.get("risk_band", "Low"),
        "factor_breakdown": [
            {
                "code": "OUTLET_ANOMALY_DENSITY",
                "explanation": f"{int(row.get('anomaly_count', 0))} out of {int(row.get('total_vendors', 0))} outlets show anomalous sales patterns.",
            },
            {
                "code": "STATE_CRIME_SIGNAL",
                "explanation": "State-level crime trend signal applied uniformly across all districts.",
            },
        ],
        "raw_signals": {
            "anomaly_density": round(float(row.get("anomaly_density", 0)), 3),
            "mean_anomaly_score": round(float(row.get("mean_anomaly_score", 0)), 3),
            "total_vendors": int(row.get("total_vendors", 0)),
        },
        "recommended_action": row.get("recommended_action", "Monitor"),
    }


def explain_offender(row: dict) -> dict:
    """Return explanation for a repeat offender profile."""
    return {
        "entity_type": "Offender",
        "entity_id": row.get("offender_id", "Unknown"),
        "family_id": row.get("family_id", "Unknown"),
        "kingpin_id": row.get("kingpin_id", "Unknown"),
        "risk_score": row.get("repeat_score", 0),
        "risk_band": row.get("risk_band", "Low"),
        "factor_breakdown": [
            {
                "code": "REPEAT_CASE_PATTERN",
                "explanation": f"{int(row.get('total_cases', 0))} linked cases are associated with this offender profile.",
            },
            {
                "code": "NETWORK_LINKAGE",
                "explanation": "Profile is connected to family and kingpin entities for backward and forward linkage analysis.",
            },
            {
                "code": "ROUTE_STORAGE_OVERLAP",
                "explanation": f"{int(row.get('storage_points', 0))} storage points and {int(row.get('checkposts', 0))} check-post touches are linked.",
            },
        ],
        "raw_signals": {
            "total_cases": int(row.get("total_cases", 0)),
            "night_activity_share": round(float(row.get("night_activity_share", 0)), 3),
            "total_penalty": float(row.get("total_penalty", 0)),
            "total_seizure_litres": round(float(row.get("total_seizure_litres", 0)), 1),
        },
        "audit_note": "Offender fields use official FIR records when provided; otherwise they are integration-ready aggregate-derived intelligence until FIR/person masters are connected.",
    }


def explain_route(row: dict) -> dict:
    """Return explanation for a route risk score."""
    return {
        "entity_type": "Route",
        "entity_id": row.get("route_id", "Unknown"),
        "route_name": row.get("route_name", "Unknown"),
        "risk_score": row.get("route_risk_score", 0),
        "risk_band": row.get("risk_band", "Low"),
        "factor_breakdown": [
            {
                "code": "ROUTE_CASE_DENSITY",
                "explanation": f"{int(row.get('case_count', 0))} linked case patterns are associated with this corridor.",
            },
            {
                "code": "CHECKPOST_OVERLAP",
                "explanation": "Route has check-post touchpoints for interception planning.",
            },
            {
                "code": "NIGHT_MOVEMENT",
                "explanation": f"{float(row.get('night_activity_share', 0)):.0%} of linked movement patterns occur at night.",
            },
        ],
        "raw_signals": {
            "linked_offenders": int(row.get("linked_offenders", 0)),
            "linked_kingpins": int(row.get("linked_kingpins", 0)),
            "storage_points": int(row.get("storage_points", 0)),
            "top_crime_type": row.get("top_crime_type", "Unknown"),
        },
        "recommended_action": row.get("recommended_action", "Monitor"),
        "audit_note": "Route fields use official seizure/check-post records when provided; otherwise they are integration-ready aggregate-derived intelligence until vehicle/check-post seizure records are connected.",
    }
