"""
Load generated ExciseShield intelligence outputs into Supabase.

Prerequisite:
1. Run supabase/schema.sql in the Supabase SQL Editor.
2. Set SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY in environment or .env.
3. Run: python scripts/supabase_sync.py
"""
from __future__ import annotations

import ast
import hashlib
import json
import sys
from datetime import date
from pathlib import Path
from typing import Any

import pandas as pd

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT))

from backend.app.db.supabase_client import service_client

PROCESSED_DIR = ROOT / "data" / "processed"
DEMO_DIR = ROOT / "data" / "demo"


def _read_csv(name: str) -> pd.DataFrame:
    path = PROCESSED_DIR / name
    if not path.exists():
        return pd.DataFrame()
    return pd.read_csv(path)


def _read_json(name: str) -> list[dict]:
    path = DEMO_DIR / name
    if not path.exists():
        return []
    with open(path) as f:
        data = json.load(f)
    return data if isinstance(data, list) else []


def _safe(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): _safe(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_safe(item) for item in value]
    if pd.isna(value):
        return None
    if hasattr(value, "item"):
        return _safe(value.item())
    if isinstance(value, str) and value.startswith("["):
        try:
            return ast.literal_eval(value)
        except (SyntaxError, ValueError):
            return value
    return value


INT_COLUMNS = {
    "station_watchlist": {"case_count", "linked_offenders", "linked_kingpins"},
    "route_watchlist": {"case_count", "linked_offenders", "linked_kingpins"},
    "checkpost_watchlist": {"case_count", "linked_offenders"},
    "storage_point_watchlist": {"case_count", "linked_offenders", "linked_kingpins"},
    "kingpin_profiles": {"linked_offenders", "linked_cases"},
    "product_compliance": {"size_ml"},
}

NUMERIC_COLUMNS = {
    "station_master": {"lat", "lng"},
    "station_watchlist": {"lat", "lng", "station_risk_score"},
    "route_watchlist": {"route_risk_score"},
    "checkpost_watchlist": {"checkpost_score"},
    "storage_point_watchlist": {"storage_score"},
    "offender_profiles": {"repeat_score"},
    "kingpin_profiles": {"centrality_score"},
    "product_compliance": {"product_risk_score"},
}

BOOL_COLUMNS = {
    "station_master": {"official_boundary_available"},
    "station_watchlist": {"official_boundary_available"},
}


def _as_int(value: Any) -> int | None:
    value = _safe(value)
    if value is None:
        return None
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def _as_float(value: Any) -> float | None:
    value = _safe(value)
    if value is None:
        return None
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return None
    return parsed if pd.notna(parsed) else None


def _as_bool(value: Any) -> bool:
    value = _safe(value)
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    if isinstance(value, str):
        return value.strip().lower() in {"true", "1", "yes", "y"}
    return bool(value)


def _coerce_for_table(table: str, row: dict) -> dict:
    for col in INT_COLUMNS.get(table, set()):
        if col in row:
            row[col] = _as_int(row[col])
    for col in NUMERIC_COLUMNS.get(table, set()):
        if col in row:
            row[col] = _as_float(row[col])
    for col in BOOL_COLUMNS.get(table, set()):
        if col in row:
            row[col] = _as_bool(row[col])
    return row


def _payload(row: dict) -> dict:
    return {str(k): _safe(v) for k, v in row.items()}


def _hash_id(*parts: Any) -> str:
    raw = "::".join(str(part or "") for part in parts)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:24]


def _chunked(rows: list[dict], size: int = 500):
    for index in range(0, len(rows), size):
        yield rows[index:index + size]


def _upsert(table: str, rows: list[dict], conflict: str, dry_run: bool = False) -> int:
    if conflict:
        deduped = {}
        for row in rows:
            key = row.get(conflict)
            if key is not None:
                deduped[str(key)] = row
        if len(deduped) != len(rows):
            print(f"[dedupe] {table}: {len(rows) - len(deduped)} duplicate {conflict} rows collapsed")
        rows = list(deduped.values())
    if dry_run:
        print(f"[dry-run] {table}: {len(rows)} rows")
        return len(rows)
    client = service_client()
    if client is None:
        raise RuntimeError("SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY are required")
    total = 0
    for chunk in _chunked(rows):
        chunk = [_coerce_for_table(table, row) for row in chunk]
        client.upsert(table, chunk, on_conflict=conflict)
        total += len(chunk)
    print(f"[ok] {table}: {total} rows")
    return total


def _replace_generated_tables(tables: list[tuple[str, list[dict], str]], dry_run: bool = False) -> None:
    if dry_run:
        print("[dry-run] replace mode: generated tables would be cleared before reload")
        return
    client = service_client()
    if client is None:
        raise RuntimeError("SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY are required")
    for table, _, conflict in reversed(tables):
        client.delete_where_not_null(table, conflict)
        print(f"[replace] cleared {table}")


def build_retailers_and_risk():
    df = _read_csv("risk_scores.csv")
    retailers, risks = [], []
    for _, row in df.iterrows():
        raw = row.to_dict()
        vendor_code = str(raw.get("vendor_code"))
        lat = _safe(raw.get("lat"))
        lng = _safe(raw.get("lng"))
        retailers.append({
            "vendor_code": vendor_code,
            "vendor_name": _safe(raw.get("vendor_name")),
            "address": _safe(raw.get("address")),
            "district": _safe(raw.get("district")),
            "circle": _safe(raw.get("circle")),
            "depot_code": _safe(raw.get("depot_code")),
            "vendor_type": _safe(raw.get("vendor_type")),
            "status": _safe(raw.get("status")),
            "lat": lat,
            "lng": lng,
            "payload": _payload(raw),
        })
        risks.append({
            "vendor_code": vendor_code,
            "district": _safe(raw.get("district")),
            "risk_score": _safe(raw.get("risk_score")),
            "risk_band": _safe(raw.get("risk_band")),
            "is_anomaly": bool(raw.get("is_anomaly")) if not pd.isna(raw.get("is_anomaly")) else None,
            "recommended_action": _safe(raw.get("recommended_action")),
            "reason_codes": _safe(raw.get("reason_codes")) or [],
            "payload": _payload(raw),
        })
    return retailers, risks


def build_table_rows(csv_name: str, id_col: str, extra: dict[str, str] | None = None) -> list[dict]:
    df = _read_csv(csv_name)
    rows = []
    for _, row in df.iterrows():
        raw = row.to_dict()
        table_row = {id_col: str(raw.get(id_col))}
        for target, source in (extra or {}).items():
            table_row[target] = _safe(raw.get(source))
        table_row["payload"] = _payload(raw)
        rows.append(table_row)
    return rows


def build_alert_rows() -> list[dict]:
    rows = []
    for raw in _read_json("alerts_today.json"):
        rows.append({
            "alert_id": str(raw.get("alert_id") or _hash_id(raw.get("entity_id"), raw.get("risk_score"))),
            "generated_date": _safe(raw.get("generated_date")) or date.today().isoformat(),
            "entity_type": _safe(raw.get("entity_type")),
            "entity_id": _safe(raw.get("entity_id")),
            "vendor_name": _safe(raw.get("vendor_name")),
            "district": _safe(raw.get("district")),
            "risk_score": _safe(raw.get("risk_score")),
            "risk_band": _safe(raw.get("risk_band")),
            "probable_activity": _safe(raw.get("probable_activity")),
            "route_id": _safe(raw.get("route_id")),
            "route_name": _safe(raw.get("route_name")),
            "linked_case_id": _safe(raw.get("linked_case_id")),
            "linked_offender_id": _safe(raw.get("linked_offender_id")),
            "linked_kingpin_id": _safe(raw.get("linked_kingpin_id")),
            "source_status": _safe(raw.get("source_status")),
            "payload": _payload(raw),
        })
    return rows


def build_station_master_rows() -> list[dict]:
    df = _read_csv("station_master.csv")
    rows = []
    for _, row in df.iterrows():
        raw = row.to_dict()
        rows.append({
            "station_id": str(raw.get("station_id")),
            "station_name": _safe(raw.get("station_name")),
            "district": _safe(raw.get("district")),
            "circle": _safe(raw.get("circle")),
            "lat": _safe(raw.get("lat")),
            "lng": _safe(raw.get("lng")),
            "official_boundary_available": bool(raw.get("official_boundary_available")) if not pd.isna(raw.get("official_boundary_available")) else False,
            "boundary_source": _safe(raw.get("boundary_source")),
            "source_status": _safe(raw.get("source_status")),
            "payload": _payload(raw),
        })
    return rows


def build_cases() -> list[dict]:
    df = _read_csv("case_intelligence.csv")
    rows = []
    for _, row in df.iterrows():
        raw = row.to_dict()
        rows.append({
            "case_id": str(raw.get("case_id")),
            "case_date": _safe(raw.get("case_date")),
            "crime_type": _safe(raw.get("crime_type")),
            "district": _safe(raw.get("district")),
            "station_id": _safe(raw.get("station_id")),
            "station_name": _safe(raw.get("station_name")),
            "vendor_code": _safe(raw.get("vendor_code")),
            "offender_id": _safe(raw.get("offender_id")),
            "family_id": _safe(raw.get("family_id")),
            "kingpin_id": _safe(raw.get("kingpin_id")),
            "vehicle_reg_no": _safe(raw.get("vehicle_reg_no")),
            "route_id": _safe(raw.get("route_id")),
            "route_name": _safe(raw.get("route_name")),
            "checkpost_name": _safe(raw.get("checkpost_name")),
            "storage_point_id": _safe(raw.get("storage_point_id")),
            "time_band": _safe(raw.get("time_band")),
            "lat": _safe(raw.get("lat")),
            "lng": _safe(raw.get("lng")),
            "source_status": _safe(raw.get("source_status")),
            "payload": _payload(raw),
        })
    return rows


def build_entity_links() -> list[dict]:
    df = _read_csv("entity_links.csv")
    rows = []
    for _, row in df.iterrows():
        raw = row.to_dict()
        rows.append({
            "link_id": _hash_id(raw.get("case_id"), raw.get("source_type"), raw.get("source_id"), raw.get("target_type"), raw.get("target_id"), raw.get("link_type")),
            "source_type": _safe(raw.get("source_type")),
            "source_id": _safe(raw.get("source_id")),
            "target_type": _safe(raw.get("target_type")),
            "target_id": _safe(raw.get("target_id")),
            "link_type": _safe(raw.get("link_type")),
            "weight": _safe(raw.get("weight")) or _safe(raw.get("confidence")),
            "source_status": _safe(raw.get("source_status")),
            "payload": _payload(raw),
        })
    return rows


def build_products() -> tuple[list[dict], list[dict]]:
    products = []
    df = _read_csv("product_compliance.csv")
    for index, row in df.iterrows():
        raw = row.to_dict()
        product_code = str(raw.get("product_code") or "")
        product_id = _hash_id(product_code, raw.get("brand_name"), raw.get("size_ml"), raw.get("application_no"), index)
        products.append({
            "product_id": product_id,
            "product_code": _safe(raw.get("product_code")),
            "brand_code": _safe(raw.get("brand_code")),
            "brand_name": _safe(raw.get("brand_name")),
            "size_ml": _safe(raw.get("size_ml")),
            "approval_status": _safe(raw.get("approval_status")),
            "product_risk_score": _safe(raw.get("product_risk_score")),
            "risk_band": _safe(raw.get("risk_band")),
            "recommended_action": _safe(raw.get("recommended_action")),
            "source_status": _safe(raw.get("source_status")),
            "payload": _payload(raw),
        })

    exceptions = []
    df = _read_csv("label_master_exceptions.csv")
    for index, row in df.iterrows():
        raw = row.to_dict()
        exceptions.append({
            "exception_id": _hash_id(raw.get("application_no"), raw.get("brand_name"), index),
            "application_no": _safe(raw.get("application_no")),
            "brand_name": _safe(raw.get("brand_name")),
            "label_type": _safe(raw.get("label_type")),
            "exception_type": _safe(raw.get("exception_type")),
            "source_status": _safe(raw.get("source_status")),
            "payload": _payload(raw),
        })
    return products, exceptions


def run(dry_run: bool = False, replace: bool = False):
    retailers, risks = build_retailers_and_risk()
    products, exceptions = build_products()
    tables = [
        ("retailers", retailers, "vendor_code"),
        ("risk_scores", risks, "vendor_code"),
        ("station_master", build_station_master_rows(), "station_id"),
        ("station_watchlist", build_table_rows("station_watchlist.csv", "station_id", {
            "station_name": "station_name", "district": "district", "case_count": "case_count",
            "linked_offenders": "linked_offenders", "linked_kingpins": "linked_kingpins",
            "top_crime_type": "top_crime_type", "station_risk_score": "station_risk_score",
            "risk_band": "risk_band", "source_status": "source_status",
            "lat": "lat", "lng": "lng", "official_boundary_available": "official_boundary_available",
            "boundary_source": "boundary_source",
        }), "station_id"),
        ("daily_alerts", build_alert_rows(), "alert_id"),
        ("route_watchlist", build_table_rows("route_watchlist.csv", "route_id", {
            "route_name": "route_name", "route_type": "route_type", "from_area": "from_area",
            "to_area": "to_area", "case_count": "case_count", "linked_offenders": "linked_offenders",
            "linked_kingpins": "linked_kingpins", "top_crime_type": "top_crime_type",
            "route_risk_score": "route_risk_score", "risk_band": "risk_band",
            "recommended_action": "recommended_action", "source_status": "source_status",
        }), "route_id"),
        ("checkpost_watchlist", build_table_rows("checkpost_watchlist.csv", "checkpost_name", {
            "case_count": "case_count", "top_crime_type": "top_crime_type",
            "linked_offenders": "linked_offenders", "checkpost_score": "checkpost_score",
            "risk_band": "risk_band", "source_status": "source_status",
        }), "checkpost_name"),
        ("storage_point_watchlist", build_table_rows("storage_point_watchlist.csv", "storage_point_id", {
            "storage_type": "storage_type", "case_count": "case_count",
            "linked_offenders": "linked_offenders", "linked_kingpins": "linked_kingpins",
            "storage_score": "storage_score", "risk_band": "risk_band",
            "source_status": "source_status",
        }), "storage_point_id"),
        ("case_intelligence", build_cases(), "case_id"),
        ("offender_profiles", build_table_rows("offender_profiles.csv", "offender_id", {
            "offender_name": "offender_name", "nic_id": "nic_id", "family_id": "family_id",
            "kingpin_id": "kingpin_id", "repeat_score": "repeat_score",
            "risk_band": "risk_band", "source_status": "source_status",
        }), "offender_id"),
        ("kingpin_profiles", build_table_rows("kingpin_profiles.csv", "kingpin_id", {
            "linked_offenders": "linked_offenders", "linked_cases": "linked_cases",
            "centrality_score": "centrality_score", "risk_band": "risk_band",
            "source_status": "source_status",
        }), "kingpin_id"),
        ("entity_links", build_entity_links(), "link_id"),
        ("product_compliance", products, "product_id"),
        ("label_master_exceptions", exceptions, "exception_id"),
    ]

    total = 0
    if replace:
        _replace_generated_tables(tables, dry_run=dry_run)
    for table, rows, conflict in tables:
        total += _upsert(table, rows, conflict, dry_run=dry_run)
    print(f"Supabase sync complete: {total} rows")


if __name__ == "__main__":
    run(dry_run="--dry-run" in sys.argv, replace="--replace" in sys.argv)
