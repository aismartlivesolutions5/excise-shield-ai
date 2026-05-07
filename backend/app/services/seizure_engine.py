"""
Vehicle Seizure & Route Risk Intelligence Engine
- Route risk scoring from seizure data per district/corridor
- Vehicle repeat-offender watchlist
"""
import logging
import numpy as np
import pandas as pd
from pathlib import Path

logger = logging.getLogger(__name__)
PROCESSED_DIR = Path(__file__).parents[3] / "data" / "processed"

OFFENSE_SEVERITY = {
    "SPURIOUS": 1.0, "NDPL": 0.9, "GANJA": 0.85, "ID_LIQUOR": 0.7, "DPL": 0.5,
}


def score_routes(seizure_df: pd.DataFrame) -> pd.DataFrame:
    today = pd.Timestamp.now().normalize()
    df = seizure_df.copy()
    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    df["severity"] = df["item_seized"].map(OFFENSE_SEVERITY).fillna(0.5)
    df["days_ago"] = (today - df["date"]).dt.days.clip(0, 1825)
    df["recency_w"] = np.exp(-df["days_ago"] / 365)

    rows = []
    for district, grp in df.groupby("district"):
        n = len(grp)
        avg_val = grp["value_inr"].mean()
        avg_sev = grp["severity"].mean()
        recency = grp["recency_w"].max()
        dominant = grp["item_seized"].value_counts().index[0]
        unique_vehs = grp["vehicle_number"].nunique()

        recent_6m = grp[grp["days_ago"] <= 180]
        prior_6m = grp[(grp["days_ago"] > 180) & (grp["days_ago"] <= 365)]
        trend = len(recent_6m) / (len(prior_6m) + 1e-9) - 1.0

        risk = round(
            min(n / 20, 1.0) * 35
            + avg_sev * 30
            + recency * 20
            + min(avg_val / 500000, 1.0) * 15,
            1
        )
        risk = min(risk, 100)
        rows.append({
            "district": district,
            "total_seizures": n,
            "unique_vehicles": unique_vehs,
            "avg_seizure_value_inr": round(avg_val, 0),
            "total_value_inr": round(grp["value_inr"].sum(), 0),
            "dominant_crime": dominant,
            "recent_6m_seizures": len(recent_6m),
            "trend_vs_prior": round(trend, 3),
            "route_risk_score": risk,
            "risk_band": (
                "Critical" if risk >= 75 else
                "High" if risk >= 55 else
                "Medium" if risk >= 35 else "Low"
            ),
            "last_seizure_date": grp["date"].max().strftime("%Y-%m-%d"),
        })

    result = pd.DataFrame(rows).sort_values("route_risk_score", ascending=False)
    result.to_csv(PROCESSED_DIR / "route_risk.csv", index=False)
    logger.info("Route risk: %d districts scored", len(result))
    return result


def score_vehicles(seizure_df: pd.DataFrame) -> pd.DataFrame:
    today = pd.Timestamp.now().normalize()
    df = seizure_df.copy()
    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    df["severity"] = df["item_seized"].map(OFFENSE_SEVERITY).fillna(0.5)
    df["days_ago"] = (today - df["date"]).dt.days.clip(0, 1825)

    rows = []
    for veh, grp in df.groupby("vehicle_number"):
        n = len(grp)
        risk = round(
            min(n / 5, 1.0) * 50
            + grp["severity"].mean() * 30
            + (1 - grp["days_ago"].min() / 1825) * 20,
            1
        )
        rows.append({
            "vehicle_number": veh,
            "vehicle_type": (grp["vehicle_type"].dropna().mode().iloc[0] if not grp["vehicle_type"].dropna().empty else "Unknown"),
            "total_seizures": n,
            "dominant_crime": grp["item_seized"].value_counts().index[0],
            "districts_active": ", ".join(grp["district"].unique()[:3]),
            "total_value_seized_inr": round(grp["value_inr"].sum(), 0),
            "last_seizure_date": grp["date"].max().strftime("%Y-%m-%d"),
            "vehicle_risk_score": round(risk, 1),
            "is_repeat_vehicle": n >= 2,
        })

    result = pd.DataFrame(rows).sort_values("vehicle_risk_score", ascending=False)
    result.to_csv(PROCESSED_DIR / "vehicle_risk.csv", index=False)
    logger.info("Vehicle risk: %d vehicles | %d repeat", len(result), result["is_repeat_vehicle"].sum())
    return result


def run_seizure_pipeline(seizure_df: pd.DataFrame) -> tuple:
    routes = score_routes(seizure_df)
    vehicles = score_vehicles(seizure_df)
    return routes, vehicles
