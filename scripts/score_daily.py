"""
Master pipeline: ingest → clean → features → anomaly → hotspot → risk → alerts → FIR/seizure intel.
Run this once to build all processed outputs.
Usage: python scripts/score_daily.py
"""
import logging
import sys
from pathlib import Path

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT))

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler()],
)
logger = logging.getLogger(__name__)

import shutil
import pandas as pd

RAW_DIR = ROOT / "data" / "raw"
RAW_DIR.mkdir(parents=True, exist_ok=True)

PARENT_DIR = ROOT.parent
FILES = [
    "MONTH WISE DATA ID NDPL DPL GANJA FROM 2019 TO 09-02-2026.xlsx",
    "Retailer Info.xlsx",
    "Retailer Wise Sales(in).xlsx",
    "Retailer Sales Year wise -1.xlsx",
    "Brand & Supplier Info.xlsx",
    "Label Approvals_2025_2026.xlsx",
    "Statement Pharma Molasses and Distillery March 26.xlsx",
]

for fname in FILES:
    src = PARENT_DIR / fname
    dst = RAW_DIR / fname
    if src.exists() and not dst.exists():
        shutil.copy2(src, dst)
        logger.info("Copied %s to data/raw/", fname)


def run():
    from backend.app.services.data_loader import load_all
    from backend.app.services.data_cleaner import (
        clean_retailers, clean_sales_daily, clean_crime_monthly, clean_brands, clean_labels
    )
    from backend.app.services.feature_engineering import (
        build_crime_features, build_retailer_features, build_district_crime_proxy
    )
    from backend.app.services.anomaly_engine import detect_sales_anomalies
    from backend.app.services.hotspot_engine import (
        compute_crime_hotspots, compute_district_hotspots, compute_spatial_clusters
    )
    from backend.app.services.risk_engine import score_retailers, score_districts
    from backend.app.services.alert_engine import generate_alerts, generate_district_alerts
    from backend.app.services.graph_engine import build_repeat_entity_profiles
    from backend.app.services.case_intelligence_engine import build_case_intelligence
    from backend.app.services.fir_nlp_engine import build_fir_nlp_outputs
    from backend.app.services.product_compliance_engine import build_product_compliance

    logger.info("=" * 60)
    logger.info("ExciseShield AI — Daily Score Pipeline")
    logger.info("=" * 60)

    # ── Phase 1–9: Core pipeline (unchanged) ─────────────────────
    logger.info("[1/12] Loading raw data...")
    raw = load_all()

    logger.info("[2/12] Cleaning data...")
    retailers = clean_retailers(raw["retailers"])
    sales = clean_sales_daily(raw["sales_daily"])
    crime = clean_crime_monthly(raw["crime_monthly"])
    brands = clean_brands(raw["brands"])
    labels = clean_labels(raw["labels"])

    logger.info("[3/12] Building features...")
    crime_features = build_crime_features(crime)
    retailer_features = build_retailer_features(retailers, sales)
    build_district_crime_proxy(retailers, sales, crime_features)

    logger.info("[4/12] Detecting sales anomalies...")
    anomaly_scores = detect_sales_anomalies(retailer_features)

    logger.info("[5/12] Computing hotspots...")
    crime_hotspots = compute_crime_hotspots(crime_features)
    district_hotspots = compute_district_hotspots(retailers, anomaly_scores, crime_hotspots)
    compute_spatial_clusters(retailers, anomaly_scores)

    logger.info("[6/12] Scoring retailers...")
    risk_scores = score_retailers(
        retailer_features, anomaly_scores, district_hotspots, crime_hotspots
    )

    logger.info("[7/12] Scoring districts...")
    district_risk = score_districts(district_hotspots, crime_hotspots)

    logger.info("[8/12] Building case intelligence and linkages...")
    intelligence = build_case_intelligence(retailers, risk_scores, crime_features, crime_hotspots)
    build_fir_nlp_outputs(intelligence.get("case_intelligence") if intelligence else None)

    logger.info("[9/12] Generating alerts...")
    generate_alerts(
        risk_scores,
        retailers,
        top_n=100,
        case_intelligence=intelligence.get("case_intelligence") if intelligence else None,
    )
    generate_district_alerts(district_risk)

    logger.info("[9B/12] Building brand and label compliance intelligence...")
    build_product_compliance(brands, labels)

    logger.info("[9C/12] Building repeat entity profiles...")
    build_repeat_entity_profiles(
        retailers,
        risk_scores,
        intelligence.get("offender_profiles") if intelligence else None,
    )

    # ── Phase 10–12: FIR / Seizure / NLP intelligence ────────────
    logger.info("[10/12] Generating FIR + seizure synthetic intelligence...")
    try:
        from scripts.generate_synthetic_data import run as gen_synthetic
        fir_df, seizure_df = gen_synthetic()
    except Exception as e:
        logger.warning("Synthetic data generation failed: %s", e)
        fir_df = seizure_df = None

    logger.info("[11/12] Running FIR intelligence engine (person risk + kingpin graph)...")
    if fir_df is not None and not fir_df.empty:
        try:
            from backend.app.services.fir_engine import run_fir_pipeline
            run_fir_pipeline(fir_df)
        except Exception as e:
            logger.warning("FIR engine failed: %s", e)

    logger.info("[12/12] Running seizure/route engine + NLP analysis...")
    if seizure_df is not None and not seizure_df.empty:
        try:
            from backend.app.services.seizure_engine import run_seizure_pipeline
            run_seizure_pipeline(seizure_df)
        except Exception as e:
            logger.warning("Seizure engine failed: %s", e)

    if fir_df is not None and not fir_df.empty:
        try:
            from backend.app.services.nlp_engine import analyze_fir_corpus
            _, corpus_stats = analyze_fir_corpus(fir_df)
            logger.info("NLP corpus: %s", corpus_stats)
        except Exception as e:
            logger.warning("NLP engine failed: %s", e)

    logger.info("=" * 60)
    logger.info("Pipeline complete. Outputs in data/processed/ and data/demo/")
    logger.info("Start API:       uvicorn backend.app.main:app --reload")
    logger.info("Build React UI:   npm run build --prefix frontend")
    logger.info("Open Dashboard:   http://localhost:8000/app/")
    logger.info("=" * 60)


if __name__ == "__main__":
    run()
