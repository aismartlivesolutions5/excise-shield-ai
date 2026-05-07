"""
Feature engineering for ExciseShield AI.
Produces retailer features, crime trend features, and district risk inputs.
"""
import logging
from pathlib import Path
import pandas as pd
import numpy as np

logger = logging.getLogger(__name__)

PROCESSED_DIR = Path(__file__).parents[3] / "data" / "processed"
PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

SEVERITY_WEIGHTS = {
    "SPURIOUS": 1.0,
    "GANJA": 0.9,
    "NDPL": 0.8,
    "ID_LIQUOR": 0.7,
    "DPL": 0.5,
}


# ── Crime trend features ───────────────────────────────────────────────────────

def build_crime_features(crime_df: pd.DataFrame) -> pd.DataFrame:
    """
    From monthly crime data, compute rolling trend features per crime type.
    Returns one row per (crime_type, year, month) with growth signals.
    """
    df = crime_df.sort_values(["crime_type", "period"]).copy()
    df = df[df["period"].notna()]

    rows = []
    for ctype, grp in df.groupby("crime_type"):
        grp = grp.sort_values("period").reset_index(drop=True)
        grp["roll_3m"] = grp["cases"].rolling(3, min_periods=1).mean()
        grp["roll_6m"] = grp["cases"].rolling(6, min_periods=1).mean()
        grp["roll_12m"] = grp["cases"].rolling(12, min_periods=1).mean()
        grp["mom_growth"] = grp["cases"].pct_change().fillna(0).clip(-2, 5)
        grp["trend_3m_vs_6m"] = (grp["roll_3m"] / grp["roll_6m"].replace(0, np.nan)).fillna(1) - 1
        grp["severity_weight"] = SEVERITY_WEIGHTS.get(ctype, 0.5)
        rows.append(grp)

    result = pd.concat(rows, ignore_index=True)
    _save(result, "crime_features.csv")
    logger.info("Crime features built: %d rows", len(result))
    return result


# ── Retailer / sales features ──────────────────────────────────────────────────

def build_retailer_features(
    retailers: pd.DataFrame,
    sales: pd.DataFrame,
) -> pd.DataFrame:
    """
    For each retailer compute baseline sales stats and deviation signals.
    """
    sales = sales.copy()
    sales["month"] = sales["date"].dt.to_period("M")
    sales["week"] = sales["date"].dt.isocalendar().week.astype(int)
    sales["is_weekend"] = sales["date"].dt.dayofweek >= 5

    master_cols = [
        c for c in [
            "vendor_code", "vendor_name", "address", "district", "circle",
            "depot_code", "vendor_type", "lat", "lng", "status",
        ]
        if c in retailers.columns
    ]
    retailer_master = (
        retailers[master_cols]
        .dropna(subset=["vendor_code"])
        .drop_duplicates("vendor_code")
        .copy()
    )

    # Per-vendor aggregates
    vendor_stats = (
        sales.groupby("vendor_code")
        .agg(
            total_records=("sale_value", "count"),
            mean_daily_bottles=("total_bottles", "mean"),
            std_daily_bottles=("total_bottles", "std"),
            mean_daily_value=("sale_value", "mean"),
            std_daily_value=("sale_value", "std"),
            total_value=("sale_value", "sum"),
            total_bottles=("total_bottles", "sum"),
            last_sale_date=("date", "max"),
            first_sale_date=("date", "min"),
        )
        .reset_index()
    )
    vendor_stats["active_days"] = (
        vendor_stats["last_sale_date"] - vendor_stats["first_sale_date"]
    ).dt.days.clip(lower=1)
    vendor_stats["cv_bottles"] = (
        vendor_stats["std_daily_bottles"] / vendor_stats["mean_daily_bottles"].replace(0, np.nan)
    ).fillna(0)

    # District-level baseline
    district_stats = (
        sales.groupby("district")["total_bottles"]
        .agg(dist_mean="mean", dist_std="std")
        .reset_index()
    )
    # Vendor-type stats from retailer master
    type_stats = None
    if "vendor_type" in retailers.columns and "vendor_code" in retailers.columns:
        type_map = retailers[["vendor_code", "vendor_type", "district"]].copy()
        vendor_stats = vendor_stats.merge(type_map, on="vendor_code", how="left")
        type_stats = (
            sales.merge(type_map[["vendor_code", "vendor_type"]], on="vendor_code", how="left")
            .groupby("vendor_type")["total_bottles"]
            .agg(type_mean="mean", type_std="std")
            .reset_index()
        )
        vendor_stats = vendor_stats.merge(type_stats, on="vendor_type", how="left")

    vendor_stats = vendor_stats.merge(district_stats, on="district", how="left")

    # z-score relative to district mean
    vendor_stats["z_score_district"] = (
        (vendor_stats["mean_daily_bottles"] - vendor_stats["dist_mean"])
        / vendor_stats["dist_std"].replace(0, np.nan)
    ).fillna(0).clip(-5, 10)

    # recent spike: last 30 days vs historical mean
    cutoff = sales["date"].max() - pd.Timedelta(days=30)
    recent = (
        sales[sales["date"] >= cutoff]
        .groupby("vendor_code")["total_bottles"]
        .mean()
        .rename("recent_30d_mean")
        .reset_index()
    )
    vendor_stats = vendor_stats.merge(recent, on="vendor_code", how="left")
    vendor_stats["spike_ratio"] = (
        vendor_stats["recent_30d_mean"] / vendor_stats["mean_daily_bottles"].replace(0, np.nan)
    ).fillna(1).clip(0, 20)

    # sales gap: days since last sale
    latest_date = sales["date"].max()
    vendor_stats["days_since_last_sale"] = (
        latest_date - vendor_stats["last_sale_date"]
    ).dt.days.fillna(999)
    vendor_stats["has_sales_gap"] = vendor_stats["days_since_last_sale"] > 30

    # Keep every active retailer in the compliance register. Vendors with no
    # usable sales rows are still relevant for inspection planning.
    sales_feature_cols = [
        c for c in vendor_stats.columns
        if c not in {"vendor_name", "address", "circle", "depot_code", "vendor_type", "district", "lat", "lng", "status"}
    ]
    vendor_stats = retailer_master.merge(vendor_stats[sales_feature_cols], on="vendor_code", how="left")

    numeric_defaults = {
        "total_records": 0,
        "mean_daily_bottles": 0,
        "std_daily_bottles": 0,
        "mean_daily_value": 0,
        "std_daily_value": 0,
        "total_value": 0,
        "total_bottles": 0,
        "active_days": 0,
        "cv_bottles": 0,
        "type_mean": 0,
        "type_std": 0,
        "dist_mean": 0,
        "dist_std": 0,
        "z_score_district": 0,
        "recent_30d_mean": 0,
        "spike_ratio": 0,
    }
    for col, default in numeric_defaults.items():
        if col in vendor_stats.columns:
            vendor_stats[col] = pd.to_numeric(vendor_stats[col], errors="coerce").fillna(default)

    vendor_stats["first_sale_date"] = pd.to_datetime(vendor_stats.get("first_sale_date"), errors="coerce")
    vendor_stats["last_sale_date"] = pd.to_datetime(vendor_stats.get("last_sale_date"), errors="coerce")
    latest_date = sales["date"].max()
    vendor_stats["days_since_last_sale"] = (
        latest_date - vendor_stats["last_sale_date"]
    ).dt.days.fillna(999).astype(int)
    vendor_stats["has_sales_gap"] = vendor_stats["days_since_last_sale"] > 30
    vendor_stats["no_sales_flag"] = vendor_stats["total_records"].fillna(0).astype(float) == 0

    _save(vendor_stats, "retailer_features.csv")
    logger.info("Retailer features built: %d vendors", len(vendor_stats))
    return vendor_stats


def build_district_crime_proxy(
    retailers: pd.DataFrame,
    sales: pd.DataFrame,
    crime_features: pd.DataFrame,
) -> pd.DataFrame:
    """
    Since crime data is state-level, proxy district crime risk by combining
    sales anomaly density and crime trend signals.
    """
    dist_sales = (
        sales.groupby("district")
        .agg(
            total_vendors=("vendor_code", "nunique"),
            total_value=("sale_value", "sum"),
            mean_daily_bottles=("total_bottles", "mean"),
            std_daily_bottles=("total_bottles", "std"),
        )
        .reset_index()
    )

    # Latest crime trend signal (most recent 6 months)
    latest = crime_features.sort_values("period").groupby("crime_type").tail(6)
    crime_trend = (
        latest.groupby("crime_type")
        .agg(avg_trend=("trend_3m_vs_6m", "mean"), severity=("severity_weight", "first"))
        .reset_index()
    )
    weighted_trend = (crime_trend["avg_trend"] * crime_trend["severity"]).sum() / crime_trend["severity"].sum()

    dist_sales["state_crime_trend"] = float(weighted_trend)
    dist_sales["district_risk_proxy"] = (
        dist_sales["std_daily_bottles"] / dist_sales["mean_daily_bottles"].replace(0, np.nan)
    ).fillna(0).clip(0, 5)

    _save(dist_sales, "district_features.csv")
    return dist_sales


def _save(df: pd.DataFrame, name: str) -> None:
    path = PROCESSED_DIR / name
    df.to_csv(path, index=False)
    logger.info("Saved %s (%d rows)", name, len(df))
