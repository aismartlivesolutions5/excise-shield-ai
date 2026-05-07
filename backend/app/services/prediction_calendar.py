"""
Seasonal Crime Prediction Calendar
Uses trained hotspot ML model to forecast HIGH_RISK probability for next 3 months.
"""
import logging
import json
from pathlib import Path
from datetime import date
from dateutil.relativedelta import relativedelta

import pandas as pd
import numpy as np

logger = logging.getLogger(__name__)
PROCESSED_DIR = Path(__file__).parents[3] / "data" / "processed"
MODEL_DIR = Path(__file__).parents[3] / "artifacts" / "models"

CRIME_SEVERITY = {"SPURIOUS": 1.0, "GANJA": 0.9, "NDPL": 0.85, "ID_LIQUOR": 0.7, "DPL": 0.5}

SEASONAL_PATTERNS = {
    1: 0.90, 2: 0.85, 3: 0.80, 4: 0.75,
    5: 0.85, 6: 0.95, 7: 1.00, 8: 0.95,
    9: 0.90, 10: 0.85, 11: 0.95, 12: 1.10,
}

CRIME_SEASON = {
    "GANJA":    {6: 1.2, 7: 1.3, 8: 1.2, 10: 1.1, 11: 1.0},
    "NDPL":     {3: 1.1, 4: 1.2, 5: 1.3, 12: 1.2, 1: 1.1},
    "SPURIOUS": {12: 1.3, 1: 1.2, 11: 1.1, 4: 1.1},
    "ID_LIQUOR":{6: 1.1, 7: 1.2, 11: 1.1, 12: 1.2},
    "DPL":      {10: 1.1, 11: 1.1, 12: 1.2},
}


def _load_model_and_cols():
    mp = MODEL_DIR / "hotspot_model.pkl"
    cp = MODEL_DIR / "hotspot_feature_cols.pkl"
    if not mp.exists() or not cp.exists():
        return None, None
    try:
        import joblib
        return joblib.load(mp), joblib.load(cp)
    except Exception as e:
        logger.warning("Could not load hotspot model: %s", e)
        return None, None


def _rule_based_forecast(crime_features: pd.DataFrame, months_ahead: int = 3) -> list:
    today = date.today()
    df = crime_features.copy()
    df["period"] = pd.to_datetime(df["period"], errors="coerce")
    df = df.dropna(subset=["period"]).sort_values(["crime_type", "period"])

    forecast = []
    for i in range(1, months_ahead + 1):
        target_date = today + relativedelta(months=i)
        mo = target_date.month
        yr = target_date.year
        season_weight = SEASONAL_PATTERNS.get(mo, 1.0)

        for ctype in df["crime_type"].unique():
            grp = df[df["crime_type"] == ctype].sort_values("period")
            if grp.empty:
                continue
            recent_avg = float(grp.tail(3)["cases"].mean())
            hist_max = float(grp["cases"].max())
            base_prob = min(recent_avg / (hist_max + 1e-9) * season_weight, 1.0)
            crime_season_w = CRIME_SEASON.get(ctype, {}).get(mo, 1.0)
            prob = min(base_prob * crime_season_w, 1.0)

            forecast.append({
                "year": yr,
                "month": mo,
                "month_name": target_date.strftime("%b %Y"),
                "crime_type": ctype,
                "predicted_probability": round(prob, 3),
                "predicted_risk_level": (
                    "HIGH" if prob >= 0.65 else "MEDIUM" if prob >= 0.40 else "LOW"
                ),
                "severity_weight": CRIME_SEVERITY.get(ctype, 0.5),
                "composite_score": round(prob * CRIME_SEVERITY.get(ctype, 0.5) * 100, 1),
                "method": "rule_based",
            })

    return forecast


def _ml_forecast(crime_features: pd.DataFrame, months_ahead: int = 3) -> list:
    model, feature_cols = _load_model_and_cols()
    if model is None:
        return []

    today = date.today()
    df = crime_features.copy()
    df["period"] = pd.to_datetime(df["period"], errors="coerce")
    df = df.dropna(subset=["period"]).sort_values(["crime_type", "period"])

    crime_types = df["crime_type"].unique().tolist()
    forecast = []

    for i in range(1, months_ahead + 1):
        target_date = today + relativedelta(months=i)
        mo = target_date.month
        yr = target_date.year

        for ctype in crime_types:
            grp = df[df["crime_type"] == ctype].sort_values("period")
            if len(grp) < 7:
                continue

            row_vals = {
                "year_norm": (yr - 2019) / 7.0,
                "quarter": (mo - 1) // 3 + 1,
                "month_num": mo,
                "is_post_2022": int(yr >= 2022),
                "cases_t": float(grp.iloc[-1]["cases"]),
                "cases_lag1": float(grp.iloc[-2]["cases"]) if len(grp) >= 2 else 0,
                "cases_lag2": float(grp.iloc[-3]["cases"]) if len(grp) >= 3 else 0,
                "cases_lag3": float(grp.iloc[-4]["cases"]) if len(grp) >= 4 else 0,
                "cases_lag4": float(grp.iloc[-5]["cases"]) if len(grp) >= 5 else 0,
                "cases_lag5": float(grp.iloc[-6]["cases"]) if len(grp) >= 6 else 0,
                "roll3_mean": float(grp.tail(3)["cases"].mean()),
                "roll6_mean": float(grp.tail(6)["cases"].mean()),
                "roll3_std": float(grp.tail(3)["cases"].std() + 1e-9),
                "roll6_std": float(grp.tail(6)["cases"].std() + 1e-9),
                "roll3_vs_roll6": float(grp.tail(3)["cases"].mean() / (grp.tail(6)["cases"].mean() + 1e-9)),
                "cases_accel": float(grp.iloc[-1]["cases"] - grp.iloc[-2]["cases"]) if len(grp) >= 2 else 0,
                "cases_decel": float(grp.iloc[-2]["cases"] - grp.iloc[-3]["cases"]) if len(grp) >= 3 else 0,
                "mom_growth": float(grp.iloc[-1].get("mom_growth", 0)),
                "trend_3m_vs_6m": float(grp.iloc[-1].get("trend_3m_vs_6m", 0)),
                "severity_weight": float(CRIME_SEVERITY.get(ctype, 0.5)),
            }
            for ct in crime_types:
                row_vals[f"ct_{ct}"] = 1 if ct == ctype else 0

            try:
                row_df = pd.DataFrame([row_vals])
                for c in feature_cols:
                    if c not in row_df.columns:
                        row_df[c] = 0
                row_df = row_df[feature_cols].fillna(0)
                prob = float(model.predict_proba(row_df)[0][1])
            except Exception as e:
                logger.warning("ML forecast failed for %s: %s", ctype, e)
                continue

            season_w = CRIME_SEASON.get(ctype, {}).get(mo, 1.0)
            prob = min(prob * season_w, 1.0)

            forecast.append({
                "year": yr,
                "month": mo,
                "month_name": target_date.strftime("%b %Y"),
                "crime_type": ctype,
                "predicted_probability": round(prob, 3),
                "predicted_risk_level": (
                    "HIGH" if prob >= 0.65 else "MEDIUM" if prob >= 0.40 else "LOW"
                ),
                "severity_weight": CRIME_SEVERITY.get(ctype, 0.5),
                "composite_score": round(prob * CRIME_SEVERITY.get(ctype, 0.5) * 100, 1),
                "method": "ml",
            })

    return forecast


def build_prediction_calendar(crime_features: pd.DataFrame, months_ahead: int = 3) -> pd.DataFrame:
    ml_fc = _ml_forecast(crime_features, months_ahead)
    if ml_fc:
        forecast = ml_fc
        logger.info("Prediction calendar: ML forecast (%d entries)", len(forecast))
    else:
        forecast = _rule_based_forecast(crime_features, months_ahead)
        logger.info("Prediction calendar: rule-based forecast (%d entries)", len(forecast))

    df = pd.DataFrame(forecast)
    df.to_csv(PROCESSED_DIR / "prediction_calendar.csv", index=False)
    return df
