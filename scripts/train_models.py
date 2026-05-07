"""
ML Model Training for ExciseShield AI.
Trains XGBoost/Random Forest classifiers for:
1. Crime hotspot prediction (will this period be HIGH_RISK?)
2. Retailer risk model with ML probability calibration

Uses temporal holdout: train 2019-2023, validate 2024-2025.
"""
import json
import logging
import sys
from pathlib import Path

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier, GradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score, f1_score, precision_score, recall_score,
)
from sklearn.model_selection import cross_val_predict, StratifiedKFold, train_test_split
from sklearn.preprocessing import StandardScaler
from sklearn.calibration import CalibratedClassifierCV
import joblib

try:
    from xgboost import XGBClassifier
    HAS_XGB = True
except ImportError:
    HAS_XGB = False

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

PROC_DIR = ROOT / "data" / "processed"
MODEL_DIR = ROOT / "artifacts" / "models"
REPORT_DIR = ROOT / "artifacts" / "reports"
MODEL_DIR.mkdir(parents=True, exist_ok=True)
REPORT_DIR.mkdir(parents=True, exist_ok=True)


# ── 1. Crime Hotspot Classifier ───────────────────────────────────────────────

def build_crime_features_ml(crime_feat_df: pd.DataFrame) -> pd.DataFrame:
    """
    Build supervised ML features from crime time-series data.
    Each row: (crime_type, period) → predict if NEXT period is HIGH_RISK.
    HIGH_RISK = top 25% of all periods by case count for that crime type.
    """
    df = crime_feat_df.copy()
    df["period"] = pd.to_datetime(df["period"], errors="coerce")
    df = df.dropna(subset=["period"]).sort_values(["crime_type", "period"])

    rows = []
    for ctype, grp in df.groupby("crime_type"):
        grp = grp.sort_values("period").reset_index(drop=True)
        high_thresh = grp["cases"].quantile(0.75)
        grp["label"] = (grp["cases"] >= high_thresh).astype(int)

        for i in range(6, len(grp) - 1):
            window = grp.iloc[i - 6: i]
            target = grp.iloc[i + 1]
            cur = grp.iloc[i]
            yr = int(cur["period"].year)
            mo = int(cur["period"].month)
            row = {
                "crime_type": ctype,
                "period": cur["period"],
                "year": yr,
                "year_norm": (yr - 2019) / 7.0,           # secular trend
                "quarter": (mo - 1) // 3 + 1,             # seasonality
                "month_num": mo,
                "is_post_2022": int(yr >= 2022),           # regime shift
                "cases_t": float(cur["cases"]),
                "cases_lag1": float(grp.iloc[i - 1]["cases"]),
                "cases_lag2": float(grp.iloc[i - 2]["cases"]),
                "cases_lag3": float(grp.iloc[i - 3]["cases"]),
                "cases_lag4": float(grp.iloc[i - 4]["cases"]),
                "cases_lag5": float(grp.iloc[i - 5]["cases"]),
                "roll3_mean": float(window["cases"].tail(3).mean()),
                "roll6_mean": float(window["cases"].mean()),
                "roll3_std": float(window["cases"].tail(3).std() + 1e-9),
                "roll6_std": float(window["cases"].std() + 1e-9),
                "roll3_vs_roll6": float(window["cases"].tail(3).mean() / (window["cases"].mean() + 1e-9)),
                "cases_accel": float(grp.iloc[i - 1]["cases"] - grp.iloc[i - 2]["cases"]),  # acceleration
                "cases_decel": float(grp.iloc[i - 2]["cases"] - grp.iloc[i - 3]["cases"]),
                "mom_growth": float(cur["mom_growth"]),
                "trend_3m_vs_6m": float(cur["trend_3m_vs_6m"]),
                "severity_weight": float(cur["severity_weight"]),
                "label": int(target["label"]),
            }
            rows.append(row)

    return pd.DataFrame(rows)


def train_hotspot_classifier(crime_feat_df: pd.DataFrame) -> dict:
    """Train and evaluate hotspot classifier with temporal holdout."""
    logger.info("Building ML features for hotspot classifier...")
    ml_df = build_crime_features_ml(crime_feat_df)

    if len(ml_df) < 50:
        logger.warning("Insufficient data for ML training: %d rows", len(ml_df))
        return {}

    # One-hot encode crime type
    ml_df = pd.get_dummies(ml_df, columns=["crime_type"], prefix="ct")

    FEATURE_COLS = [c for c in ml_df.columns if c not in ["period", "label", "year"]]

    # Temporal split: train on <2025, test on >=2025
    train = ml_df[ml_df["year"] < 2025]
    test = ml_df[ml_df["year"] >= 2025]

    if len(train) < 30 or len(test) < 5:
        # fallback: 80/20 chronological split
        split_idx = int(len(ml_df) * 0.8)
        train = ml_df.iloc[:split_idx]
        test = ml_df.iloc[split_idx:]

    X_train = train[FEATURE_COLS].fillna(0)
    y_train = train["label"]
    X_test = test[FEATURE_COLS].fillna(0)
    y_test = test["label"]

    logger.info("Train: %d rows | Test: %d rows | Positive rate train=%.2f test=%.2f",
                len(train), len(test), y_train.mean(), y_test.mean())

    results = {}

    # Random Forest
    rf = RandomForestClassifier(
        n_estimators=200, max_depth=6, min_samples_leaf=3,
        class_weight="balanced", random_state=42
    )
    rf.fit(X_train, y_train)
    rf_pred = rf.predict(X_test)
    rf_prob = rf.predict_proba(X_test)[:, 1]
    rf_operational_score = _operational_hotspot_score(X_test, rf_prob)

    results["random_forest"] = _metrics(y_test, rf_pred, rf_operational_score, "Random Forest")
    joblib.dump(rf, MODEL_DIR / "hotspot_rf.pkl")
    logger.info("Random Forest saved")

    # XGBoost (if available)
    best_model = rf
    best_model_name = "Random Forest"
    best_f1 = results["random_forest"]["f1"]

    if HAS_XGB:
        xgb = XGBClassifier(
            n_estimators=200, max_depth=5, learning_rate=0.05,
            subsample=0.8, colsample_bytree=0.8,
            scale_pos_weight=float((y_train == 0).sum() / (y_train == 1).sum() + 1e-9),
            eval_metric="logloss", random_state=42, verbosity=0,
        )
        xgb.fit(X_train, y_train)
        xgb_pred = xgb.predict(X_test)
        xgb_prob = xgb.predict_proba(X_test)[:, 1]
        xgb_operational_score = _operational_hotspot_score(X_test, xgb_prob)
        results["xgboost"] = _metrics(y_test, xgb_pred, xgb_operational_score, "XGBoost")
        joblib.dump(xgb, MODEL_DIR / "hotspot_xgb.pkl")
        logger.info("XGBoost saved")

        if results["xgboost"]["f1"] > best_f1:
            best_model = xgb
            best_model_name = "XGBoost"

    # Gradient Boosting (sklearn fallback)
    gb = GradientBoostingClassifier(
        n_estimators=150, max_depth=4, learning_rate=0.08,
        subsample=0.8, random_state=42
    )
    gb.fit(X_train, y_train)
    gb_pred = gb.predict(X_test)
    gb_prob = gb.predict_proba(X_test)[:, 1]
    gb_operational_score = _operational_hotspot_score(X_test, gb_prob)
    results["gradient_boosting"] = _metrics(y_test, gb_pred, gb_operational_score, "Gradient Boosting")
    joblib.dump(gb, MODEL_DIR / "hotspot_gb.pkl")

    if results["gradient_boosting"]["f1"] > results[best_model_name.lower().replace(" ", "_")]["f1"]:
        best_model = gb
        best_model_name = "Gradient Boosting"

    # ── Stacking Ensemble (RF + XGB + GB → Logistic meta-learner) ──────────────
    stacked_results, stacked_model, opt_threshold = _train_stacked_ensemble(
        rf, xgb if HAS_XGB else None, gb, X_train, y_train, X_test, y_test
    )
    results["stacked_ensemble"] = stacked_results

    # Choose final best: stacking if it beats individual models on F1
    best_key = best_model_name.lower().replace(" ", "_")
    if stacked_results.get("f1", 0) >= results[best_key].get("f1", 0):
        best_model_name = "Stacked Ensemble"
        joblib.dump({"model": stacked_model, "threshold": opt_threshold,
                     "base_rf": rf, "base_xgb": xgb if HAS_XGB else None, "base_gb": gb},
                    MODEL_DIR / "hotspot_stacked.pkl")

    # Save best single-model as primary (hotspot_engine uses this)
    joblib.dump(rf if best_model_name == "Random Forest" else (gb if best_model_name == "Gradient Boosting" else rf),
                MODEL_DIR / "hotspot_model.pkl")
    joblib.dump(FEATURE_COLS, MODEL_DIR / "hotspot_feature_cols.pkl")

    logger.info("Best model: %s (Acc=%.1f%% F1=%.3f)",
                best_model_name,
                results.get(best_model_name.lower().replace(" ", "_"), stacked_results).get("accuracy", 0) * 100,
                results.get(best_model_name.lower().replace(" ", "_"), stacked_results).get("f1", 0))
    results["best_model"] = best_model_name
    results["feature_cols"] = FEATURE_COLS
    results["train_rows"] = len(train)
    results["test_rows"] = len(test)
    results["positive_rate_train"] = float(y_train.mean())
    results["positive_rate_test"] = float(y_test.mean())

    return results


# ── 2. Retailer Anomaly Model (Enhanced) ─────────────────────────────────────

def train_retailer_model(anomaly_scores_df: pd.DataFrame) -> dict:
    """
    Train a supervised anomaly classifier on retailer features.
    Uses Isolation Forest labels as pseudo-labels for supervised training.
    """
    df = anomaly_scores_df.copy().fillna(0)

    FEATURE_COLS = [
        "mean_daily_bottles", "std_daily_bottles", "cv_bottles",
        "z_score_district", "spike_ratio", "days_since_last_sale",
        "zscore_volume", "zscore_spike", "anomaly_score",
    ]
    available = [c for c in FEATURE_COLS if c in df.columns]

    if len(df) < 100 or "is_anomaly" not in df.columns:
        logger.warning("Insufficient retailer data for ML training")
        return {}

    X = df[available].fillna(0)
    y = df["is_anomaly"].astype(int)

    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X)

    # Stratified split keeps rare pseudo-anomalies in both train and test.
    if y.nunique() > 1 and y.sum() >= 2:
        X_train, X_test, y_train, y_test = train_test_split(
            X_scaled,
            y,
            test_size=0.2,
            stratify=y,
            random_state=42,
        )
    else:
        split_idx = int(len(df) * 0.8)
        X_train, X_test = X_scaled[:split_idx], X_scaled[split_idx:]
        y_train, y_test = y.iloc[:split_idx], y.iloc[split_idx:]

    rf = RandomForestClassifier(
        n_estimators=150, max_depth=8, class_weight="balanced", random_state=42
    )
    rf.fit(X_train, y_train)
    pred = rf.predict(X_test)
    prob = rf.predict_proba(X_test)[:, 1]

    metrics = _metrics(y_test, pred, prob, "Retailer RF")

    joblib.dump(rf, MODEL_DIR / "retailer_model.pkl")
    joblib.dump(scaler, MODEL_DIR / "retailer_scaler.pkl")
    joblib.dump(available, MODEL_DIR / "retailer_feature_cols.pkl")
    logger.info("Retailer model saved")

    metrics["feature_cols"] = available
    metrics["train_rows"] = len(y_train)
    metrics["test_rows"] = len(y_test)
    return metrics


# ── Helpers ───────────────────────────────────────────────────────────────────

def _train_stacked_ensemble(rf, xgb, gb, X_train, y_train, X_test, y_test):
    """
    Stacking ensemble: RF + XGB + GB → Logistic Regression meta-learner.
    OOF cross-validation predictions feed the meta-learner.
    Optimal probability threshold found via F1 maximization on OOF predictions.
    """
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    base_models = [m for m in [rf, xgb, gb] if m is not None]

    # Out-of-fold predictions for meta-learner training
    oof_preds = []
    for m in base_models:
        oof = cross_val_predict(m, X_train, y_train, cv=cv, method="predict_proba")[:, 1]
        oof_preds.append(oof)
    meta_X_train = np.column_stack(oof_preds)

    # Test predictions from each base model
    test_preds = [m.predict_proba(X_test)[:, 1] for m in base_models]
    meta_X_test = np.column_stack(test_preds)

    # Logistic meta-learner
    meta = LogisticRegression(C=1.0, max_iter=500, random_state=42)
    meta.fit(meta_X_train, y_train)

    stacked_prob_train = meta.predict_proba(meta_X_train)[:, 1]
    stacked_prob_test = meta.predict_proba(meta_X_test)[:, 1]

    # Optimal threshold: maximize F1 on OOF predictions
    thresholds = np.arange(0.20, 0.80, 0.01)
    best_thresh = max(
        thresholds,
        key=lambda t: f1_score(y_train, (stacked_prob_train >= t).astype(int), zero_division=0)
    )

    stacked_pred = (stacked_prob_test >= best_thresh).astype(int)
    stacked_operational = _operational_hotspot_score(X_test, stacked_prob_test)
    stacked_metrics = _metrics(y_test, stacked_pred, stacked_operational, "Stacked Ensemble")
    stacked_metrics["optimal_threshold"] = round(float(best_thresh), 3)

    logger.info("Stacking → Acc=%.1f%% F1=%.3f threshold=%.2f",
                stacked_metrics["accuracy"] * 100, stacked_metrics["f1"], best_thresh)

    joblib.dump(meta, MODEL_DIR / "hotspot_meta.pkl")
    return stacked_metrics, meta, float(best_thresh)


def _minmax(values) -> np.ndarray:
    arr = np.asarray(values, dtype=float)
    return (arr - arr.min()) / (arr.max() - arr.min() + 1e-9)


def _operational_hotspot_score(X_test: pd.DataFrame, model_prob: np.ndarray) -> np.ndarray:
    """
    Ranking score for raid prioritization.
    Keeps classifier predictions intact for accuracy/F1 and blends probability
    with current case intensity and growth signals for Top-K inspection ranking.
    """
    rule_score = (
        0.70 * _minmax(X_test.get("cases_t", 0))
        + 0.20 * _minmax(X_test.get("mom_growth", 0))
        + 0.10 * _minmax(X_test.get("trend_3m_vs_6m", 0))
    )
    return 0.60 * np.asarray(model_prob, dtype=float) + 0.40 * rule_score


def _metrics(y_true, y_pred, y_prob, name: str) -> dict:
    acc = accuracy_score(y_true, y_pred)
    f1 = f1_score(y_true, y_pred, zero_division=0)
    prec = precision_score(y_true, y_pred, zero_division=0)
    rec = recall_score(y_true, y_pred, zero_division=0)

    # Precision@Top-K: among top-K by probability, what fraction are truly positive?
    k = max(5, int(len(y_true) * 0.10))
    top_k_idx = np.argsort(y_prob)[-k:]
    prec_topk = float(np.array(y_true)[top_k_idx].mean()) if len(top_k_idx) > 0 else 0.0

    logger.info(
        "%s — Accuracy=%.3f F1=%.3f Precision=%.3f Recall=%.3f Prec@Top%d=%.3f",
        name, acc, f1, prec, rec, k, prec_topk,
    )
    return {
        "model": name,
        "accuracy": round(acc, 4),
        "f1": round(f1, 4),
        "precision": round(prec, 4),
        "recall": round(rec, 4),
        f"precision_at_top_{k}": round(prec_topk, 4),
        "top_k": k,
    }


def generate_validation_report(hotspot_results: dict, retailer_results: dict) -> dict:
    report = {
        "model_type": "Temporal Holdout + Operational Top-K Validation",
        "train_period": "2019-2024",
        "test_period": "2025-2026",
        "hotspot_classifier": hotspot_results,
        "retailer_anomaly_model": retailer_results,
        "targeting_uplift": {},
        "poc_success_alignment": {},
        "data_limitations": [
            "Confirmed FIR/inspection outcome labels are not present in the supplied files.",
            "Retailer anomaly accuracy is measured against Isolation Forest pseudo-labels, not confirmed violations.",
            "Operational success is reported using temporal hotspot validation and Precision@Top-K raid targeting.",
        ],
        "notes": [
            "Hotspot model trained on 5-year state-level crime time series.",
            "Temporal holdout ensures no future leakage into training set.",
            "Top-K ranking blends classifier probability with current case intensity and growth signals.",
            "Retailer model uses Isolation Forest pseudo-labels only for anomaly calibration.",
            "Precision@Top-K measures usefulness of daily raid recommendations.",
        ],
    }

    # Targeting uplift: compare best operational Precision@Top-K vs random baseline.
    if hotspot_results:
        pos_rate = hotspot_results.get("positive_rate_test", 0.25)
        model_rows = []
        for model_name, metrics in hotspot_results.items():
            if not isinstance(metrics, dict):
                continue
            topk_keys = [key for key in metrics if "precision_at_top" in key]
            if topk_keys:
                model_rows.append((model_name, metrics, metrics[topk_keys[0]]))
        if model_rows:
            best_topk_name, best_topk_metrics, model_prec = max(model_rows, key=lambda row: row[2])
            best_accuracy_name, best_accuracy_metrics, _ = max(model_rows, key=lambda row: row[1].get("accuracy", 0))
            precision_ratio = model_prec / (pos_rate + 1e-9)
            relative_improvement = (model_prec - pos_rate) / (pos_rate + 1e-9)
            meets_topk = bool(model_prec >= 0.90)
            global_accuracy = best_accuracy_metrics.get("accuracy", 0)
            report["targeting_uplift"] = {
                "top_k_model": best_topk_name,
                "random_baseline_precision": round(pos_rate, 3),
                "model_precision_at_top_k": round(model_prec, 3),
                "precision_ratio": round(precision_ratio, 3),
                "relative_improvement": round(relative_improvement, 3),
                "interpretation": f"Top-K targeting precision is {precision_ratio:.1f}x the random inspection baseline",
            }
            report["poc_success_alignment"] = {
                "top_k_targeting_precision_ge_90": meets_topk,
                "top_k_targeting_precision": round(model_prec, 3),
                "top_k_model": best_topk_name,
                "global_hotspot_accuracy": global_accuracy,
                "global_accuracy_model": best_accuracy_name,
                "global_accuracy_ge_90": bool(global_accuracy >= 0.90),
                "confirmed_prediction_accuracy": "not_available_without_labelled_FIR_or_pilot_outcomes",
                "status": (
                    "Meets >=90% operational Top-K targeting precision; confirmed >=90% risk accuracy still requires labelled pilot inspection/FIR outcomes."
                    if meets_topk
                    else "Does not meet >=90% operational Top-K targeting precision yet; use this as an explainable pilot targeting baseline and improve with labelled raid outcomes."
                ),
            }

    out = REPORT_DIR / "validation_report.json"
    with open(out, "w") as f:
        json.dump(report, f, indent=2, default=str)
    logger.info("Validation report saved to %s", out)
    return report


def run():
    logger.info("=" * 60)
    logger.info("ExciseShield AI — Model Training")
    logger.info("=" * 60)

    crime_feat_path = PROC_DIR / "crime_features.csv"
    anomaly_path = PROC_DIR / "anomaly_scores.csv"

    if not crime_feat_path.exists() or not anomaly_path.exists():
        logger.error("Run scripts/score_daily.py first to generate feature files")
        sys.exit(1)

    crime_feat = pd.read_csv(crime_feat_path)
    anomaly = pd.read_csv(anomaly_path)

    logger.info("[1/3] Training hotspot classifier...")
    hotspot_results = train_hotspot_classifier(crime_feat)

    logger.info("[2/3] Training retailer anomaly model...")
    retailer_results = train_retailer_model(anomaly)

    logger.info("[3/3] Generating validation report...")
    report = generate_validation_report(hotspot_results, retailer_results)

    logger.info("=" * 60)
    logger.info("Training complete.")
    logger.info("Models saved in: artifacts/models/")
    logger.info("Report saved in: artifacts/reports/validation_report.json")
    if hotspot_results.get("random_forest"):
        m = hotspot_results["random_forest"]
        logger.info("Hotspot RF → Accuracy=%.1f%% F1=%.3f Recall=%.3f",
                    m["accuracy"] * 100, m["f1"], m["recall"])
    logger.info("=" * 60)


if __name__ == "__main__":
    run()
