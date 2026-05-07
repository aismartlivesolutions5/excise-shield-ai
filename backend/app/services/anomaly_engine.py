"""
Anomaly detection for retailer sales using Isolation Forest + robust Z-score.
"""
import logging
from pathlib import Path
import pandas as pd
import numpy as np
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler

logger = logging.getLogger(__name__)
PROCESSED_DIR = Path(__file__).parents[3] / "data" / "processed"


def _robust_zscore(series: pd.Series) -> pd.Series:
    med = series.median()
    mad = (series - med).abs().median()
    return ((series - med) / (mad * 1.4826 + 1e-9))


def detect_sales_anomalies(retailer_features: pd.DataFrame) -> pd.DataFrame:
    """
    Run Isolation Forest + robust Z-score on retailer sales features.
    Returns the input DataFrame enriched with anomaly scores.
    """
    df = retailer_features.copy()

    feature_cols = [
        "mean_daily_bottles",
        "cv_bottles",
        "spike_ratio",
        "z_score_district",
    ]
    available = [c for c in feature_cols if c in df.columns]
    X = df[available].fillna(0).values

    # Isolation Forest
    iso = IsolationForest(n_estimators=200, contamination=0.08, random_state=42)
    df["if_score"] = iso.fit_predict(X)          # -1 = anomaly
    df["if_decision"] = iso.decision_function(X)  # lower = more anomalous

    # Robust Z-score on sales volume and spike ratio
    if "mean_daily_bottles" in df.columns:
        df["zscore_volume"] = _robust_zscore(df["mean_daily_bottles"]).clip(-5, 10)
    if "spike_ratio" in df.columns:
        df["zscore_spike"] = _robust_zscore(df["spike_ratio"]).clip(-5, 10)

    # Combined anomaly score (0-1)
    iso_norm = (-df["if_decision"] - df["if_decision"].min()) / (
        df["if_decision"].max() - df["if_decision"].min() + 1e-9
    )
    zv = df.get("zscore_volume", pd.Series(0, index=df.index)).clip(0, 10) / 10
    zs = df.get("zscore_spike", pd.Series(0, index=df.index)).clip(0, 10) / 10

    df["anomaly_score"] = (0.5 * iso_norm + 0.3 * zv + 0.2 * zs).clip(0, 1)
    df["is_anomaly"] = df["anomaly_score"] > 0.6

    out = PROCESSED_DIR / "anomaly_scores.csv"
    df.to_csv(out, index=False)
    logger.info("Anomaly detection done: %d anomalies out of %d",
                df["is_anomaly"].sum(), len(df))
    return df
