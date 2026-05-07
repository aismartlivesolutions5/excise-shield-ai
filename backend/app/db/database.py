"""
In-memory data store for PoC.
Loads all processed data at startup and caches it in module-level state.
Replace with PostgreSQL/SQLite when persistent storage is needed.
"""
import json
import logging
import os
from pathlib import Path
from typing import Optional
import pandas as pd
from backend.app.db.supabase_client import service_client

logger = logging.getLogger(__name__)

PROCESSED_DIR = Path(__file__).parents[3] / "data" / "processed"
DEMO_DIR = Path(__file__).parents[3] / "data" / "demo"

_cache: dict = {}

SUPABASE_TABLES = {
    "risk_scores.csv": "risk_scores",
    "station_master.csv": "station_master",
    "case_intelligence.csv": "case_intelligence",
    "offender_profiles.csv": "offender_profiles",
    "kingpin_profiles.csv": "kingpin_profiles",
    "route_watchlist.csv": "route_watchlist",
    "checkpost_watchlist.csv": "checkpost_watchlist",
    "storage_point_watchlist.csv": "storage_point_watchlist",
    "station_watchlist.csv": "station_watchlist",
    "entity_links.csv": "entity_links",
    "product_compliance.csv": "product_compliance",
    "label_master_exceptions.csv": "label_master_exceptions",
}


def _use_supabase() -> bool:
    return os.getenv("DATABASE_BACKEND", "").lower() == "supabase"


def _load_supabase_payload(table: str) -> Optional[pd.DataFrame]:
    client = service_client()
    if client is None:
        return None
    rows = client.select_all(table, params={"select": "payload"})
    payloads = [row.get("payload") for row in rows if isinstance(row.get("payload"), dict)]
    return pd.DataFrame(payloads) if payloads else pd.DataFrame()


def _load_csv(name: str) -> Optional[pd.DataFrame]:
    if _use_supabase() and name in SUPABASE_TABLES:
        try:
            df = _load_supabase_payload(SUPABASE_TABLES[name])
            if df is not None and not df.empty:
                logger.info("Loaded %s from Supabase table %s", name, SUPABASE_TABLES[name])
                return df
        except Exception as exc:
            logger.warning("Supabase load failed for %s: %s; falling back to local CSV", name, exc)
    path = PROCESSED_DIR / name
    if path.exists():
        return pd.read_csv(path)
    logger.warning("Processed file not found: %s — run scripts/score_daily.py first", name)
    return None


def get_risk_scores() -> Optional[pd.DataFrame]:
    if "risk_scores" not in _cache:
        _cache["risk_scores"] = _load_csv("risk_scores.csv")
    return _cache["risk_scores"]


def get_district_risk() -> Optional[pd.DataFrame]:
    if "district_risk" not in _cache:
        _cache["district_risk"] = _load_csv("district_risk_scores.csv")
    return _cache["district_risk"]


def get_crime_hotspots() -> Optional[pd.DataFrame]:
    if "crime_hotspots" not in _cache:
        _cache["crime_hotspots"] = _load_csv("crime_hotspots.csv")
    return _cache["crime_hotspots"]


def get_district_hotspots() -> Optional[pd.DataFrame]:
    if "district_hotspots" not in _cache:
        _cache["district_hotspots"] = _load_csv("district_hotspots.csv")
    return _cache["district_hotspots"]


def get_retailer_features() -> Optional[pd.DataFrame]:
    if "retailer_features" not in _cache:
        _cache["retailer_features"] = _load_csv("retailer_features.csv")
    return _cache["retailer_features"]


def get_anomaly_scores() -> Optional[pd.DataFrame]:
    if "anomaly_scores" not in _cache:
        _cache["anomaly_scores"] = _load_csv("anomaly_scores.csv")
    return _cache["anomaly_scores"]


def get_spatial_clusters() -> Optional[pd.DataFrame]:
    if "spatial_clusters" not in _cache:
        _cache["spatial_clusters"] = _load_csv("spatial_clusters.csv")
    return _cache["spatial_clusters"]


def get_case_intelligence() -> Optional[pd.DataFrame]:
    if "case_intelligence" not in _cache:
        _cache["case_intelligence"] = _load_csv("case_intelligence.csv")
    return _cache["case_intelligence"]


def get_offender_profiles() -> Optional[pd.DataFrame]:
    if "offender_profiles" not in _cache:
        _cache["offender_profiles"] = _load_csv("offender_profiles.csv")
    return _cache["offender_profiles"]


def get_kingpin_profiles() -> Optional[pd.DataFrame]:
    if "kingpin_profiles" not in _cache:
        _cache["kingpin_profiles"] = _load_csv("kingpin_profiles.csv")
    return _cache["kingpin_profiles"]


def get_route_watchlist() -> Optional[pd.DataFrame]:
    if "route_watchlist" not in _cache:
        _cache["route_watchlist"] = _load_csv("route_watchlist.csv")
    return _cache["route_watchlist"]


def get_vehicle_watchlist() -> Optional[pd.DataFrame]:
    if "vehicle_watchlist" not in _cache:
        _cache["vehicle_watchlist"] = _load_csv("vehicle_watchlist.csv")
    return _cache["vehicle_watchlist"]


def get_seizure_route_events() -> Optional[pd.DataFrame]:
    if "seizure_route_events" not in _cache:
        _cache["seizure_route_events"] = _load_csv("seizure_route_events.csv")
    return _cache["seizure_route_events"]


def get_checkpost_watchlist() -> Optional[pd.DataFrame]:
    if "checkpost_watchlist" not in _cache:
        _cache["checkpost_watchlist"] = _load_csv("checkpost_watchlist.csv")
    return _cache["checkpost_watchlist"]


def get_storage_point_watchlist() -> Optional[pd.DataFrame]:
    if "storage_point_watchlist" not in _cache:
        _cache["storage_point_watchlist"] = _load_csv("storage_point_watchlist.csv")
    return _cache["storage_point_watchlist"]


def get_station_watchlist() -> Optional[pd.DataFrame]:
    if "station_watchlist" not in _cache:
        _cache["station_watchlist"] = _load_csv("station_watchlist.csv")
    return _cache["station_watchlist"]


def get_station_master() -> Optional[pd.DataFrame]:
    if "station_master" not in _cache:
        _cache["station_master"] = _load_csv("station_master.csv")
    return _cache["station_master"]


def get_entity_links() -> Optional[pd.DataFrame]:
    if "entity_links" not in _cache:
        _cache["entity_links"] = _load_csv("entity_links.csv")
    return _cache["entity_links"]


def get_graph_centrality() -> Optional[pd.DataFrame]:
    if "graph_centrality" not in _cache:
        _cache["graph_centrality"] = _load_csv("graph_centrality.csv")
    return _cache["graph_centrality"]


def get_fir_text_records() -> Optional[pd.DataFrame]:
    if "fir_text_records" not in _cache:
        _cache["fir_text_records"] = _load_csv("fir_text_records.csv")
    return _cache["fir_text_records"]


def get_fir_nlp_entities() -> Optional[pd.DataFrame]:
    if "fir_nlp_entities" not in _cache:
        _cache["fir_nlp_entities"] = _load_csv("fir_nlp_entities.csv")
    return _cache["fir_nlp_entities"]


def get_fir_nlp_linkages() -> Optional[pd.DataFrame]:
    if "fir_nlp_linkages" not in _cache:
        _cache["fir_nlp_linkages"] = _load_csv("fir_nlp_linkages.csv")
    return _cache["fir_nlp_linkages"]


def get_product_compliance() -> Optional[pd.DataFrame]:
    if "product_compliance" not in _cache:
        _cache["product_compliance"] = _load_csv("product_compliance.csv")
    return _cache["product_compliance"]


def get_label_master_exceptions() -> Optional[pd.DataFrame]:
    if "label_master_exceptions" not in _cache:
        _cache["label_master_exceptions"] = _load_csv("label_master_exceptions.csv")
    return _cache["label_master_exceptions"]


def get_fir_records() -> Optional[pd.DataFrame]:
    if "fir_records" not in _cache:
        _cache["fir_records"] = _load_csv("fir_records.csv")
    return _cache["fir_records"]


def get_person_risk_profiles() -> Optional[pd.DataFrame]:
    if "person_risk_profiles" not in _cache:
        _cache["person_risk_profiles"] = _load_csv("person_risk_profiles.csv")
    return _cache["person_risk_profiles"]


def get_fir_network() -> Optional[dict]:
    if "fir_network" not in _cache:
        path = PROCESSED_DIR / "fir_network.json"
        if path.exists():
            with open(path) as f:
                _cache["fir_network"] = json.load(f)
        else:
            _cache["fir_network"] = None
    return _cache["fir_network"]


def get_fir_nlp_analysis() -> Optional[pd.DataFrame]:
    if "fir_nlp_analysis" not in _cache:
        _cache["fir_nlp_analysis"] = _load_csv("fir_nlp_analysis.csv")
    return _cache["fir_nlp_analysis"]


def get_seizure_records() -> Optional[pd.DataFrame]:
    if "seizure_records" not in _cache:
        _cache["seizure_records"] = _load_csv("seizure_records.csv")
    return _cache["seizure_records"]


def get_route_risk() -> Optional[pd.DataFrame]:
    if "route_risk" not in _cache:
        _cache["route_risk"] = _load_csv("route_risk.csv")
    return _cache["route_risk"]


def get_vehicle_risk() -> Optional[pd.DataFrame]:
    if "vehicle_risk" not in _cache:
        _cache["vehicle_risk"] = _load_csv("vehicle_risk.csv")
    return _cache["vehicle_risk"]


def get_alerts_today() -> list[dict]:
    if "alerts_today" not in _cache:
        if _use_supabase():
            try:
                client = service_client()
                if client is not None:
                    rows = client.select_all("daily_alerts", params={"select": "payload", "order": "risk_score.desc"})
                    alerts = [row.get("payload") for row in rows if isinstance(row.get("payload"), dict)]
                    if alerts:
                        _cache["alerts_today"] = alerts
                        return _cache["alerts_today"]
            except Exception as exc:
                logger.warning("Supabase load failed for alerts_today: %s; falling back to local JSON", exc)
        path = DEMO_DIR / "alerts_today.json"
        if path.exists():
            with open(path) as f:
                _cache["alerts_today"] = json.load(f)
        else:
            _cache["alerts_today"] = []
    return _cache["alerts_today"]


def invalidate_cache():
    _cache.clear()
