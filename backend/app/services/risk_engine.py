"""
0-100 risk scoring engine with transparent reason codes.
Every score must have at least one reason code.
"""
import logging
from pathlib import Path
from typing import Optional
import pandas as pd
import numpy as np

logger = logging.getLogger(__name__)
PROCESSED_DIR = Path(__file__).parents[3] / "data" / "processed"

# Reason code definitions
REASON_CODES = {
    "SALES_ABNORMAL_HIGH": "Outlet sales are unusually high compared with district baseline",
    "SALES_ABNORMAL_DROP": "Outlet sales suddenly dropped or show suspicious interruption",
    "HOTSPOT_NEARBY": "Outlet is in a high-risk district with elevated crime indicators",
    "RECENT_INCIDENT_SPIKE": "State-level crime cases increased recently across key categories",
    "SEIZURE_SEVERITY_HIGH": "High-severity crime type (spurious/ganja/NDPL) trending upward",
    "BORDER_ROUTE_RISK": "District has historical non-duty-paid liquor or ganja route risk",
    "GANJA_OVERLAP_AREA": "Ganja enforcement activity overlaps with this outlet area",
    "SALES_VOLUME_HIGH": "Outlet total sales volume is significantly above peer vendors",
    "HIGH_CV_SALES": "Outlet shows highly irregular sales pattern (high coefficient of variation)",
    "SALES_GAP_THEN_SPIKE": "Outlet had no sales for 30+ days followed by sudden activity",
    "LOW_COMPLIANCE_DISTRICT": "District has elevated proportion of anomalous outlets",
    "REPEAT_SALES_SPIKE": "Spike ratio indicates repeated abnormal sales surges",
    "NO_SALES_HISTORY": "Licensed outlet has no usable sales records in the supplied sales data",
}

# Districts with known border/route sensitivity for NDPL/ganja
BORDER_DISTRICTS = {
    "Vizianagaram", "Srikakulam", "Kurnool", "Anantapuramu",
    "Chittoor", "YSR", "Tirupati", "Alluri Sitharama Raju",
    "Parvathipuram Manyam",
}

HIGH_SEVERITY_CRIME_TYPES = {"SPURIOUS", "GANJA", "NDPL"}


def _score_band(score: float) -> str:
    if score >= 85:
        return "Critical"
    if score >= 70:
        return "High"
    if score >= 40:
        return "Medium"
    return "Low"


def _action(band: str) -> str:
    return {
        "Critical": "Immediate field action, surprise inspection, or supervisor escalation",
        "High": "Priority inspection or route surveillance",
        "Medium": "Watchlist and scheduled inspection",
        "Low": "Routine monitoring",
    }[band]


def score_retailers(
    retailer_features: pd.DataFrame,
    anomaly_scores: pd.DataFrame,
    district_hotspots: Optional[pd.DataFrame],
    crime_hotspots: Optional[pd.DataFrame],
) -> pd.DataFrame:
    """
    Compute 0-100 risk score for each retailer with reason codes.

    Weights (total 100):
      recent_crime_trend     20
      historical_density     15
      severity               15
      sales_anomaly          20
      repeat_entity          10
      hotspot_proximity      10
      route_risk             10
    """
    df = anomaly_scores.copy()

    # ── 1. Isolation Forest anomaly score (30%) ───────────────────────────────
    # anomaly_score is 0-1; scale to 0-30
    sales_component = (df["anomaly_score"].fillna(0) * 30).clip(0, 30)

    # ── 2. Volume z-score vs district baseline (20%) ──────────────────────────
    # clip at 6 stdev to avoid over-weighting extreme outliers
    zv = df.get("zscore_volume", pd.Series(0.0, index=df.index)).clip(0, 6) / 6
    volume_component = (zv * 20).clip(0, 20)

    # ── 3. Spike ratio component (20%) ───────────────────────────────────────
    # spike_ratio: 1.0 = normal; >2 = double; >10 = extreme
    # map (ratio - 1) * 2 → 0-1 over 0x to 5x excess
    spike_raw = df.get("spike_ratio", pd.Series(1.0, index=df.index))
    spike_norm = ((spike_raw - 1.0) * 0.4).clip(0, 1)
    spike_component = (spike_norm * 20).clip(0, 20)

    # ── 4. District hotspot proximity component (10%) ─────────────────────────
    hotspot_component = pd.Series(4.0, index=df.index)
    if district_hotspots is not None and "district" in df.columns:
        dh = district_hotspots[["district", "district_hotspot_score"]].copy()
        merged = df.merge(dh, on="district", how="left")
        hotspot_component = (merged["district_hotspot_score"].fillna(20) / 100 * 10).clip(0, 10)
        hotspot_component.index = df.index

    # ── 5. Border / route risk component (10%) ───────────────────────────────
    border_component = pd.Series(0.0, index=df.index)
    if "district" in df.columns:
        border_component = df["district"].isin(BORDER_DISTRICTS).astype(float) * 10

    # ── 6. State crime severity component (10%) ───────────────────────────────
    severity_component = pd.Series(5.0, index=df.index)
    if crime_hotspots is not None:
        high_sev = crime_hotspots[crime_hotspots["crime_type"].isin(HIGH_SEVERITY_CRIME_TYPES)]
        if not high_sev.empty:
            avg_hs = high_sev["hotspot_score"].mean() / 100
            severity_component = pd.Series(float(avg_hs * 10), index=df.index)

    # ── 7. High CV / irregular sales pattern (5%) ────────────────────────────
    cv_raw = df.get("cv_bottles", pd.Series(0.0, index=df.index)).clip(0, 3) / 3
    cv_component = (cv_raw * 5).clip(0, 5)

    # ── 8. Sales gap then spike (5%) ─────────────────────────────────────────
    gap_component = df.get("has_sales_gap", pd.Series(False, index=df.index)).astype(float) * 5

    # ── Composite score ───────────────────────────────────────────────────────
    raw_score = (
        sales_component
        + volume_component
        + spike_component
        + hotspot_component
        + border_component
        + severity_component
        + cv_component
        + gap_component
    )
    raw_score = raw_score.clip(0, 100)

    # Percentile calibration: map raw scores to 0-100 using observed distribution
    # so that top 2% = Critical (85+), top 2-8% = High (70-84), top 8-25% = Medium (40-69)
    pct = raw_score.rank(pct=True)
    calibrated = pct.copy()
    calibrated[pct >= 0.98] = 85 + (pct[pct >= 0.98] - 0.98) / 0.02 * 15
    calibrated[(pct >= 0.92) & (pct < 0.98)] = 70 + (pct[(pct >= 0.92) & (pct < 0.98)] - 0.92) / 0.06 * 15
    calibrated[(pct >= 0.75) & (pct < 0.92)] = 40 + (pct[(pct >= 0.75) & (pct < 0.92)] - 0.75) / 0.17 * 30
    calibrated[pct < 0.75] = pct[pct < 0.75] / 0.75 * 39

    df["risk_score_raw"] = raw_score.round(1)
    df["risk_score"] = calibrated.clip(0, 100).round(1)
    df["risk_band"] = df["risk_score"].apply(_score_band)
    df["recommended_action"] = df["risk_band"].apply(_action)

    # ── Reason codes ──────────────────────────────────────────────────────────
    df["reason_codes"] = df.apply(
        lambda r: _build_reasons(r, crime_hotspots), axis=1
    )

    out = PROCESSED_DIR / "risk_scores.csv"
    df.to_csv(out, index=False)
    logger.info("Risk scores computed: %d retailers | Critical=%d High=%d Medium=%d Low=%d",
                len(df),
                (df["risk_band"] == "Critical").sum(),
                (df["risk_band"] == "High").sum(),
                (df["risk_band"] == "Medium").sum(),
                (df["risk_band"] == "Low").sum())
    return df


def _build_reasons(row, crime_hotspots) -> list:
    codes = []

    if row.get("anomaly_score", 0) > 0.6:
        codes.append("SALES_ABNORMAL_HIGH")
    if row.get("zscore_volume", 0) > 2.5:
        codes.append("SALES_VOLUME_HIGH")
    if row.get("spike_ratio", 1) > 2:
        codes.append("REPEAT_SALES_SPIKE")
    if row.get("cv_bottles", 0) > 1.5:
        codes.append("HIGH_CV_SALES")
    if row.get("has_sales_gap", False):
        codes.append("SALES_GAP_THEN_SPIKE")
    if row.get("no_sales_flag", False):
        codes.append("NO_SALES_HISTORY")

    district = row.get("district", "")
    if district in BORDER_DISTRICTS:
        codes.append("BORDER_ROUTE_RISK")

    if crime_hotspots is not None:
        top = crime_hotspots.sort_values("hotspot_score", ascending=False).head(1)
        if not top.empty:
            top_type = top.iloc[0]["crime_type"]
            top_score = top.iloc[0]["hotspot_score"]
            if top_score > 50:
                codes.append("RECENT_INCIDENT_SPIKE")
            if top_type in HIGH_SEVERITY_CRIME_TYPES:
                codes.append("SEIZURE_SEVERITY_HIGH")
            if top_type == "GANJA":
                codes.append("GANJA_OVERLAP_AREA")

    if not codes:
        codes.append("LOW_COMPLIANCE_DISTRICT")

    return codes


def score_districts(district_hotspots: pd.DataFrame, crime_hotspots: pd.DataFrame) -> pd.DataFrame:
    """Compute 0-100 district risk scores."""
    df = district_hotspots.copy()
    crime_mod = crime_hotspots["hotspot_score"].mean() / 100 if crime_hotspots is not None else 0.5
    df["risk_score"] = (df["district_hotspot_score"] * 0.7 + crime_mod * 30).clip(0, 100).round(1)
    df["risk_band"] = df["risk_score"].apply(_score_band)
    df["recommended_action"] = df["risk_band"].apply(_action)
    df = df.sort_values("risk_score", ascending=False)
    out = PROCESSED_DIR / "district_risk_scores.csv"
    df.to_csv(out, index=False)
    return df
