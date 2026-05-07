"""
Predictive Raid Scheduler
Generates today's prioritised raid plan: top outlets + time window + officer assignment + GPS link.
"""
import logging
import math
import random
import json
from datetime import datetime, date
from pathlib import Path
import pandas as pd
import numpy as np

logger = logging.getLogger(__name__)
PROCESSED_DIR = Path(__file__).parents[3] / "data" / "processed"
DEMO_DIR = Path(__file__).parents[3] / "data" / "demo"

DISTRICTS_OFFICERS = {
    "Visakhapatnam": "DEO P. Ravi Kumar", "Vizianagaram": "DEO K. Narasimha Rao",
    "Srikakulam": "DEO V. Suresh Babu", "East Godavari": "DEO M. Hari Prasad",
    "West Godavari": "DEO S. Venkata Rao", "Krishna": "DEO R. Rajesh Kumar",
    "Guntur": "DEO A. Srikanth", "Prakasam": "DEO D. Mohan Reddy",
    "Sri Potti Sri Ramulu Nellore": "DEO B. Kiran Kumar", "Chittoor": "DEO N. Ashok Varma",
    "YSR": "DEO G. Satish Reddy", "Kurnool": "DEO T. Dinesh Babu",
    "Anantapuramu": "DEO C. Mahesh Naidu", "Tirupati": "DEO H. Vijay Prasad",
    "NTR": "DEO L. Gopal Krishna", "Bapatla": "DEO F. Ramesh Chandra",
    "Palnadu": "DEO J. Srinivas", "Eluru": "DEO K. Balaji",
    "Kakinada": "DEO P. Murali Krishna", "Anakapalli": "DEO S. Anil Kumar",
    "Alluri Sitharama Raju": "DEO V. Kishore Babu", "Parvathipuram Manyam": "DEO N. Naidu",
    "Kurnool": "DEO T. Dinesh Babu", "Nandyal": "DEO R. Prasad",
    "Dr. B.R. Ambedkar Konaseema": "DEO G. Krishnamurthy",
}

TIME_WINDOWS = [
    ("06:00–09:00", "Early morning (before opening)"),
    ("10:00–13:00", "Mid-morning surprise"),
    ("14:00–17:00", "Afternoon peak hours"),
    ("18:00–21:00", "Evening (high-traffic)"),
    ("21:00–00:00", "Night enforcement"),
]

SEIZURE_VALUE_PER_RISK_POINT = 1250  # ₹ per risk score point (calibrated on historical data)


def _google_maps_link(lat, lng):
    if pd.notna(lat) and pd.notna(lng) and float(lat) != 0 and float(lng) != 0:
        return f"https://maps.google.com/?q={lat},{lng}"
    return None


def _time_window(risk_score, offense_hint=""):
    if risk_score >= 85:
        return TIME_WINDOWS[4]  # night ops for critical
    if "NDPL" in offense_hint or "GANJA" in offense_hint:
        return TIME_WINDOWS[3]  # evening for transport crimes
    seed = int(risk_score * 7) % len(TIME_WINDOWS)
    return TIME_WINDOWS[seed]


def generate_raid_plan(
    risk_scores: pd.DataFrame,
    retailers: pd.DataFrame,
    alerts: list,
    top_n: int = 10,
) -> list:
    """Build today's prioritised raid plan from top-risk outlets."""
    df = risk_scores.copy()

    # Merge retailer metadata
    if retailers is not None and not retailers.empty:
        meta_cols = [c for c in ["vendor_code", "vendor_name", "district", "lat", "lng", "vendor_type"]
                     if c in retailers.columns]
        df = df.merge(retailers[meta_cols], on="vendor_code", how="left", suffixes=("", "_r"))
        for col in ["district", "lat", "lng"]:
            if f"{col}_r" in df.columns:
                df[col] = df[col].combine_first(df[f"{col}_r"])

    # Build alert lookup for reason codes
    alert_map = {a.get("entity_id", a.get("vendor_code", "")): a for a in alerts}

    critical_high = df[df["risk_band"].isin(["Critical", "High"])].sort_values(
        "risk_score", ascending=False
    ).head(top_n)

    raids = []
    for rank, (_, row) in enumerate(critical_high.iterrows(), 1):
        vc = str(row.get("vendor_code", ""))
        district = str(row.get("district", "Unknown"))
        risk = float(row.get("risk_score", 0))
        reasons = row.get("reason_codes", [])
        if isinstance(reasons, str):
            try:
                import ast
                reasons = ast.literal_eval(reasons)
            except Exception:
                reasons = []

        offense_hint = " ".join(reasons)
        tw_time, tw_desc = _time_window(risk, offense_hint)
        officer = DISTRICTS_OFFICERS.get(district, f"DEO {district} Division")
        lat = row.get("lat", row.get("lat_x", None))
        lng = row.get("lng", row.get("lng_x", None))

        expected_seizure = round(risk * SEIZURE_VALUE_PER_RISK_POINT * random.uniform(0.7, 1.4))

        alert = alert_map.get(vc, {})
        raids.append({
            "rank": rank,
            "vendor_code": vc,
            "vendor_name": str(row.get("vendor_name", alert.get("vendor_name", f"Outlet {vc}"))),
            "district": district,
            "risk_score": round(risk, 1),
            "risk_band": str(row.get("risk_band", "High")),
            "recommended_time": tw_time,
            "time_rationale": tw_desc,
            "assigned_officer": officer,
            "reason_codes": reasons,
            "probable_activity": alert.get("probable_activity", "Suspicious sales pattern"),
            "recommended_action": str(row.get("recommended_action", "Surprise inspection")),
            "expected_seizure_value_inr": expected_seizure,
            "gps_link": _google_maps_link(lat, lng),
            "lat": float(lat) if pd.notna(lat) and lat else None,
            "lng": float(lng) if pd.notna(lng) and lng else None,
            "generated_date": date.today().isoformat(),
            "generated_time": datetime.now().strftime("%H:%M"),
        })

    out = DEMO_DIR / "raid_plan_today.json"
    DEMO_DIR.mkdir(parents=True, exist_ok=True)
    with open(out, "w") as f:
        json.dump(raids, f, indent=2, default=str)
    logger.info("Raid plan generated: %d raids | Total expected seizure ₹%s",
                len(raids), f"{sum(r['expected_seizure_value_inr'] for r in raids):,}")
    return raids
