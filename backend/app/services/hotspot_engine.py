"""
Hotspot scoring engine using crime trend analysis, ML predictions, and spatial clustering.
"""
import logging
from pathlib import Path
import pandas as pd
import numpy as np

logger = logging.getLogger(__name__)
PROCESSED_DIR = Path(__file__).parents[3] / "data" / "processed"
MODEL_DIR = Path(__file__).parents[3] / "artifacts" / "models"

CRIME_SEVERITY = {"SPURIOUS": 1.0, "GANJA": 0.9, "NDPL": 0.8, "ID_LIQUOR": 0.7, "DPL": 0.5}


def _get_ml_hotspot_probs(crime_features: pd.DataFrame) -> dict:
    """
    Use trained ML model to predict HIGH_RISK probability for each crime type
    in the next period. Returns {crime_type: probability}.
    """
    model_path = MODEL_DIR / "hotspot_model.pkl"
    cols_path = MODEL_DIR / "hotspot_feature_cols.pkl"
    if not model_path.exists() or not cols_path.exists():
        return {}

    try:
        import joblib
        import pandas as pd

        model = joblib.load(model_path)
        feature_cols = joblib.load(cols_path)

        df = crime_features.copy()
        df["period"] = pd.to_datetime(df["period"], errors="coerce")
        df = df.dropna(subset=["period"]).sort_values(["crime_type", "period"])

        # One-hot encode crime type (must match training schema)
        df_oh = pd.get_dummies(df, columns=["crime_type"], prefix="ct")

        probs = {}
        for ctype in crime_features["crime_type"].unique():
            grp = df[df["crime_type"] == ctype].sort_values("period")
            if len(grp) < 7:
                continue
            latest = grp.tail(6)
            row_vals = {
                "cases_t": float(grp.iloc[-1]["cases"]),
                "cases_lag1": float(grp.iloc[-2]["cases"]) if len(grp) >= 2 else 0,
                "cases_lag2": float(grp.iloc[-3]["cases"]) if len(grp) >= 3 else 0,
                "cases_lag3": float(grp.iloc[-4]["cases"]) if len(grp) >= 4 else 0,
                "roll3_mean": float(latest["cases"].tail(3).mean()),
                "roll6_mean": float(latest["cases"].mean()),
                "roll3_std": float(latest["cases"].tail(3).std() + 1e-9),
                "roll6_std": float(latest["cases"].std() + 1e-9),
                "mom_growth": float(grp.iloc[-1]["mom_growth"]),
                "trend_3m_vs_6m": float(grp.iloc[-1]["trend_3m_vs_6m"]),
                "severity_weight": float(CRIME_SEVERITY.get(ctype, 0.5)),
                "month_num": int(grp.iloc[-1]["period"].month),
            }
            # Add one-hot crime type cols
            for ct in crime_features["crime_type"].unique():
                row_vals[f"ct_{ct}"] = 1 if ct == ctype else 0

            row_df = pd.DataFrame([row_vals])
            # Align columns
            for c in feature_cols:
                if c not in row_df.columns:
                    row_df[c] = 0
            row_df = row_df[feature_cols].fillna(0)

            prob = model.predict_proba(row_df)[0][1]
            probs[ctype] = float(prob)

        logger.info("ML hotspot probabilities: %s", {k: f"{v:.2f}" for k, v in probs.items()})
        return probs

    except Exception as e:
        logger.warning("ML hotspot prediction failed: %s — using rule scores only", e)
        return {}


def compute_crime_hotspots(crime_features: pd.DataFrame) -> pd.DataFrame:
    """
    Compute hotspot scores per crime type blending rule-based trend analysis
    with ML model predictions. ML probabilities are blended 40/60 with rules.
    """
    df = crime_features.copy()
    df = df[df["period"].notna()].sort_values(["crime_type", "period"])

    # Get ML probabilities (falls back gracefully if model not trained yet)
    ml_probs = _get_ml_hotspot_probs(crime_features)

    hotspots = []
    for ctype, grp in df.groupby("crime_type"):
        grp = grp.sort_values("period").reset_index(drop=True)
        latest = grp.tail(6)

        avg_cases = latest["cases"].mean()
        trend = latest["trend_3m_vs_6m"].mean()
        mom = latest["mom_growth"].mean()

        hist_max = grp["cases"].max()
        recency_score = avg_cases / (hist_max + 1e-9)

        rule_confidence = float(np.clip(recency_score * 0.6 + max(trend, 0) * 0.4, 0, 1))
        ml_prob = ml_probs.get(ctype, rule_confidence)

        # Blend: 60% rule + 40% ML when ML is available, else pure rule
        if ml_probs:
            confidence = 0.6 * rule_confidence + 0.4 * ml_prob
        else:
            confidence = rule_confidence

        direction = "RISING" if trend > 0.05 else ("FALLING" if trend < -0.05 else "STABLE")

        hotspots.append({
            "crime_type": ctype,
            "severity_weight": CRIME_SEVERITY.get(ctype, 0.5),
            "avg_recent_cases": round(avg_cases, 1),
            "trend_3m_vs_6m": round(trend, 4),
            "mom_growth": round(mom, 4),
            "rule_confidence": round(rule_confidence, 3),
            "ml_probability": round(ml_prob, 3),
            "confidence": round(confidence, 3),
            "trend_direction": direction,
            "hotspot_score": round(confidence * CRIME_SEVERITY.get(ctype, 0.5) * 100, 1),
        })

    result = pd.DataFrame(hotspots).sort_values("hotspot_score", ascending=False)
    out = PROCESSED_DIR / "crime_hotspots.csv"
    result.to_csv(out, index=False)
    logger.info("Crime hotspots computed: %d crime types", len(result))
    return result


def compute_district_hotspots(
    retailers: pd.DataFrame,
    anomaly_scores: pd.DataFrame,
    crime_hotspots: pd.DataFrame,
) -> pd.DataFrame:
    """
    Compute per-district hotspot scores by combining:
    - Density of anomalous retailers
    - State-level crime severity signal
    - Geographic spread of high-risk vendors
    """
    if "district" not in anomaly_scores.columns and "vendor_code" in anomaly_scores.columns:
        # merge district from retailers
        dist_map = retailers[["vendor_code", "district"]].dropna()
        anomaly_scores = anomaly_scores.merge(dist_map, on="vendor_code", how="left")

    dist_anomaly = (
        anomaly_scores.groupby("district")
        .agg(
            total_vendors=("vendor_code", "count"),
            anomaly_count=("is_anomaly", "sum"),
            mean_anomaly_score=("anomaly_score", "mean"),
            max_anomaly_score=("anomaly_score", "max"),
        )
        .reset_index()
    )
    dist_anomaly["anomaly_density"] = (
        dist_anomaly["anomaly_count"] / dist_anomaly["total_vendors"].replace(0, np.nan)
    ).fillna(0)

    # State-level crime signal broadcast to all districts
    state_crime_score = crime_hotspots["hotspot_score"].mean() / 100
    dist_anomaly["state_crime_signal"] = float(state_crime_score)

    # Combined district hotspot score
    dist_anomaly["district_hotspot_score"] = (
        dist_anomaly["anomaly_density"] * 40
        + dist_anomaly["mean_anomaly_score"] * 30
        + dist_anomaly["state_crime_signal"] * 30
    ).clip(0, 100).round(1)

    dist_anomaly = dist_anomaly.sort_values("district_hotspot_score", ascending=False)
    out = PROCESSED_DIR / "district_hotspots.csv"
    dist_anomaly.to_csv(out, index=False)
    logger.info("District hotspots computed: %d districts", len(dist_anomaly))
    return dist_anomaly


def compute_spatial_clusters(retailers: pd.DataFrame, anomaly_scores: pd.DataFrame) -> pd.DataFrame:
    """
    Spatial clustering of high-risk retailers using simple distance grid.
    Returns cluster summary with centroid lat/lng.
    """
    try:
        from sklearn.cluster import DBSCAN
        HAS_SKLEARN = True
    except ImportError:
        HAS_SKLEARN = False

    # Merge coords — drop district from anomaly_scores first to avoid suffix conflict
    if "vendor_code" in anomaly_scores.columns:
        anon = anomaly_scores.drop(columns=["district", "lat", "lng"], errors="ignore")
        merged = anon.merge(
            retailers[["vendor_code", "lat", "lng", "district"]].dropna(subset=["lat", "lng"]),
            on="vendor_code",
            how="inner",
        )
    else:
        logger.warning("Cannot compute spatial clusters: no vendor_code in anomaly_scores")
        return pd.DataFrame()

    high_risk = merged[merged["anomaly_score"] > 0.5].copy()
    if high_risk.empty or not HAS_SKLEARN:
        return pd.DataFrame()

    coords = high_risk[["lat", "lng"]].values
    eps_deg = 0.3  # ~33 km
    db = DBSCAN(eps=eps_deg, min_samples=3, metric="euclidean")
    high_risk["cluster"] = db.fit_predict(coords)

    clusters = (
        high_risk[high_risk["cluster"] >= 0]
        .groupby("cluster")
        .agg(
            vendor_count=("vendor_code", "count"),
            centroid_lat=("lat", "mean"),
            centroid_lng=("lng", "mean"),
            mean_risk=("anomaly_score", "mean"),
            district=("district", lambda x: x.mode().iloc[0] if len(x) > 0 and not x.mode().empty else "Unknown"),
        )
        .reset_index()
    )
    clusters["cluster_score"] = (clusters["mean_risk"] * 100).round(1)
    out = PROCESSED_DIR / "spatial_clusters.csv"
    clusters.to_csv(out, index=False)
    logger.info("Spatial clusters: %d clusters from %d high-risk vendors", len(clusters), len(high_risk))
    return clusters
