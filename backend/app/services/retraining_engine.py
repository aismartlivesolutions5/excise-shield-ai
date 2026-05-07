"""
Feedback → Model Retraining Loop
Reads officer feedback (inspection outcomes) to retrain the retailer anomaly model.
Tracks accuracy trend over time.
"""
import json
import logging
import time
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)
PROCESSED_DIR = Path(__file__).parents[3] / "data" / "processed"
MODEL_DIR = Path(__file__).parents[3] / "artifacts" / "models"
REPORT_DIR = Path(__file__).parents[3] / "artifacts" / "reports"
DEMO_DIR = Path(__file__).parents[3] / "data" / "demo"

POSITIVE_OUTCOMES = {"seizure_found", "violation_confirmed", "arrested", "fir_registered"}
NEGATIVE_OUTCOMES = {"clean", "no_violation", "false_alarm", "compliant"}


def _load_feedback() -> list:
    paths = [
        DEMO_DIR / "feedback.json",
        DEMO_DIR / "officer_feedback.json",
    ]
    records = []
    for p in paths:
        if p.exists():
            try:
                with open(p) as f:
                    data = json.load(f)
                    records.extend(data if isinstance(data, list) else [data])
            except Exception:
                pass
    return records


def _extract_labels(feedback: list, anomaly_df: pd.DataFrame) -> pd.DataFrame:
    """Map officer outcomes to binary labels for model retraining."""
    label_map = {}
    for fb in feedback:
        vc = str(fb.get("vendor_code", fb.get("entity_id", "")))
        outcome = str(fb.get("outcome", fb.get("action_taken", ""))).lower().replace(" ", "_")
        if any(o in outcome for o in POSITIVE_OUTCOMES):
            label_map[vc] = 1
        elif any(o in outcome for o in NEGATIVE_OUTCOMES):
            label_map[vc] = 0

    df = anomaly_df.copy()
    df["vendor_code"] = df["vendor_code"].astype(str)
    df["feedback_label"] = df["vendor_code"].map(label_map)

    # Use feedback labels where available; fallback to ML pseudo-labels
    df["final_label"] = df["feedback_label"].combine_first(df["is_anomaly"].astype(float))
    df["label_source"] = df["feedback_label"].notna().map({True: "officer_feedback", False: "pseudo_label"})

    feedback_count = df["feedback_label"].notna().sum()
    logger.info("Retraining: %d feedback labels + %d pseudo-labels", feedback_count, len(df) - feedback_count)
    return df


def retrain_with_feedback() -> dict:
    """Full retraining cycle using feedback-augmented labels."""
    t0 = time.time()
    try:
        import joblib
        from sklearn.ensemble import RandomForestClassifier
        from sklearn.preprocessing import StandardScaler
        from sklearn.metrics import accuracy_score, f1_score
    except ImportError as e:
        return {"status": "error", "message": str(e)}

    anomaly_path = PROCESSED_DIR / "anomaly_scores.csv"
    if not anomaly_path.exists():
        return {"status": "error", "message": "anomaly_scores.csv not found"}

    anomaly_df = pd.read_csv(anomaly_path)
    feedback = _load_feedback()

    if len(feedback) < 5:
        return {"status": "skipped", "message": f"Only {len(feedback)} feedback records — need ≥5 to retrain"}

    df = _extract_labels(feedback, anomaly_df)

    FEATURE_COLS = [c for c in [
        "mean_daily_bottles", "std_daily_bottles", "cv_bottles",
        "z_score_district", "spike_ratio", "days_since_last_sale",
        "zscore_volume", "zscore_spike", "anomaly_score",
    ] if c in df.columns]

    X = df[FEATURE_COLS].fillna(0).values
    y = df["final_label"].fillna(df["is_anomaly"]).astype(int).values

    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X)

    split = int(len(X) * 0.8)
    X_tr, X_te = X_scaled[:split], X_scaled[split:]
    y_tr, y_te = y[:split], y[split:]

    rf = RandomForestClassifier(n_estimators=150, max_depth=8, class_weight="balanced", random_state=42)
    rf.fit(X_tr, y_tr)
    pred = rf.predict(X_te)

    acc = float(accuracy_score(y_te, pred))
    f1 = float(f1_score(y_te, pred, zero_division=0))
    feedback_labels_used = int(df["feedback_label"].notna().sum())

    # Save updated model
    joblib.dump(rf, MODEL_DIR / "retailer_model.pkl")
    joblib.dump(scaler, MODEL_DIR / "retailer_scaler.pkl")
    joblib.dump(FEATURE_COLS, MODEL_DIR / "retailer_feature_cols.pkl")

    # Append to accuracy trend
    trend_path = REPORT_DIR / "accuracy_trend.json"
    trend = []
    if trend_path.exists():
        try:
            with open(trend_path) as f:
                trend = json.load(f)
        except Exception:
            trend = []

    trend.append({
        "timestamp": datetime.now().isoformat(),
        "accuracy": round(acc, 4),
        "f1": round(f1, 4),
        "training_rows": len(X_tr),
        "feedback_labels_used": feedback_labels_used,
        "retrain_seconds": round(time.time() - t0, 2),
    })
    with open(trend_path, "w") as f:
        json.dump(trend[-50:], f, indent=2)  # keep last 50 runs

    logger.info("Retrained retailer model → Acc=%.1f%% F1=%.3f (%d feedback labels)",
                acc * 100, f1, feedback_labels_used)
    return {
        "status": "success",
        "accuracy": round(acc, 4),
        "f1": round(f1, 4),
        "feedback_labels_used": feedback_labels_used,
        "total_training_rows": len(X_tr),
        "retrain_seconds": round(time.time() - t0, 2),
        "trend_entries": len(trend),
    }


def get_accuracy_trend() -> list:
    trend_path = REPORT_DIR / "accuracy_trend.json"
    if not trend_path.exists():
        return []
    try:
        with open(trend_path) as f:
            return json.load(f)
    except Exception:
        return []
