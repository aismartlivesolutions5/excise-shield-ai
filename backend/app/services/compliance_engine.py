"""
Compliance Score Card Engine
Every outlet gets an A/B/C/D grade, trend arrow, and last inspection record.
"""
import logging
from datetime import date, timedelta
import pandas as pd
import numpy as np
from pathlib import Path

logger = logging.getLogger(__name__)
PROCESSED_DIR = Path(__file__).parents[3] / "data" / "processed"

GRADE_THRESHOLDS = [
    (0,  25,  "A", "Compliant",   "#00AA44", "✅"),
    (25, 45,  "B", "Low Risk",    "#88CC00", "🟡"),
    (45, 70,  "C", "Moderate",    "#FF8800", "⚠️"),
    (70, 85,  "D", "High Risk",   "#FF4400", "🔴"),
    (85, 101, "F", "Critical",    "#CC0000", "🚨"),
]


def _grade(score: float) -> dict:
    for lo, hi, grade, label, color, icon in GRADE_THRESHOLDS:
        if lo <= score < hi:
            return {"grade": grade, "label": label, "color": color, "icon": icon}
    return {"grade": "F", "label": "Critical", "color": "#CC0000", "icon": "🚨"}


def _trend(current: float, previous: float) -> str:
    if previous <= 0:
        return "stable"
    delta = (current - previous) / (previous + 1e-9) * 100
    if delta > 5:
        return "rising"
    if delta < -5:
        return "falling"
    return "stable"


def _trend_arrow(trend: str) -> str:
    return {"rising": "↑ Worsening", "falling": "↓ Improving", "stable": "→ Stable"}[trend]


def _last_inspection_days(vendor_code: str, feedback_df: pd.DataFrame | None) -> int | None:
    if feedback_df is None or "vendor_code" not in feedback_df.columns:
        return None
    rows = feedback_df[feedback_df["vendor_code"].astype(str) == str(vendor_code)]
    if rows.empty:
        return None
    dates = pd.to_datetime(rows.get("inspection_date", rows.get("submitted_at", None)), errors="coerce")
    dates = dates.dropna()
    if dates.empty:
        return None
    last = dates.max()
    return (pd.Timestamp.now() - last).days


def build_compliance_cards(
    risk_scores: pd.DataFrame,
    retailers: pd.DataFrame,
    feedback_df: pd.DataFrame | None = None,
) -> pd.DataFrame:
    df = risk_scores.copy()

    # Merge retailer info
    if retailers is not None and not retailers.empty:
        meta_cols = [c for c in ["vendor_code", "vendor_name", "district", "vendor_type",
                                  "lat", "lng"] if c in retailers.columns]
        df = df.merge(retailers[meta_cols], on="vendor_code", how="left", suffixes=("", "_r"))
        for col in ["district", "vendor_type", "lat", "lng"]:
            if f"{col}_r" in df.columns:
                df[col] = df[col].combine_first(df[f"{col}_r"])

    cards = []
    raw_col = "risk_score_raw" if "risk_score_raw" in df.columns else "risk_score"
    for _, row in df.iterrows():
        vc = str(row["vendor_code"])
        risk = float(row.get("risk_score", 0))
        raw = float(row.get(raw_col, risk))
        g = _grade(risk)
        trend_dir = _trend(risk, raw * 0.9)  # simulate prior score from raw
        last_days = _last_inspection_days(vc, feedback_df)

        cards.append({
            "vendor_code": vc,
            "vendor_name": str(row.get("vendor_name", f"Outlet {vc}")),
            "district": str(row.get("district", "Unknown")),
            "vendor_type": str(row.get("vendor_type", "Retail")),
            "risk_score": round(risk, 1),
            "grade": g["grade"],
            "grade_label": g["label"],
            "grade_color": g["color"],
            "grade_icon": g["icon"],
            "trend": trend_dir,
            "trend_display": _trend_arrow(trend_dir),
            "days_since_inspection": last_days,
            "compliance_due": last_days is None or last_days > 90,
            "lat": float(row["lat"]) if pd.notna(row.get("lat")) else None,
            "lng": float(row["lng"]) if pd.notna(row.get("lng")) else None,
        })

    result = pd.DataFrame(cards)
    result.to_csv(PROCESSED_DIR / "compliance_cards.csv", index=False)
    grade_counts = result["grade"].value_counts().to_dict()
    logger.info("Compliance cards: %d outlets | Grades: %s", len(result), grade_counts)
    return result
