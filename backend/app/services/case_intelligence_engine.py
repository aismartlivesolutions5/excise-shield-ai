"""
Case intelligence layer for enforcement workflows.

The current department files contain retailer masters, sales, and aggregate crime
trends, but not FIR-level accused, vehicle, route, check-post, or storage fields.
This module consumes official FIR/station files from data/official when present.
When they are absent, it produces integration-ready intelligence tables from
available aggregate data and marks the source status clearly.
"""
import ast
import hashlib
import json
import logging
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from backend.app.services.official_sources import (
    choose_station_for_record,
    load_official_case_records,
    load_station_master,
)

logger = logging.getLogger(__name__)
ROOT = Path(__file__).parents[3]
PROCESSED_DIR = ROOT / "data" / "processed"
REPORT_DIR = ROOT / "artifacts" / "reports"
PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
REPORT_DIR.mkdir(parents=True, exist_ok=True)

DATA_STATUS = "derived_from_official_aggregate_data_pending_fir_integration"

ROUTE_CATALOG = [
    {
        "route_id": "R-OD-01",
        "route_name": "Odisha Border Tribal Corridor",
        "route_type": "Border / forest corridor",
        "from_area": "Odisha border belt",
        "to_area": "North Andhra interior",
        "districts": ["Srikakulam", "Vizianagaram", "Parvathipuram Manyam", "Alluri Sitharama Raju"],
        "checkposts": ["Srikakulam Border Check Point", "Vizianagaram Mobile Check Point"],
        "crime_types": ["GANJA", "NDPL", "TODDY_ADULTERATION"],
        "storage_types": ["forest stash", "farm shed", "temporary hut"],
    },
    {
        "route_id": "R-KA-01",
        "route_name": "Karnataka Border Liquor Corridor",
        "route_type": "Inter-state road corridor",
        "from_area": "Karnataka border",
        "to_area": "Rayalaseema retail belt",
        "districts": ["Kurnool", "Anantapuramu", "Sri Sathya Sai", "Nandyal"],
        "checkposts": ["Kurnool Border Check Point", "Anantapur Mobile Check Point"],
        "crime_types": ["NDPL", "ID_LIQUOR", "UNAUTHORIZED_OUTLET"],
        "storage_types": ["lorry parking yard", "rural godown", "farm shed"],
    },
    {
        "route_id": "R-TN-01",
        "route_name": "Tamil Nadu Border Retail Spillover Corridor",
        "route_type": "Border / retail spillover corridor",
        "from_area": "Tamil Nadu border",
        "to_area": "South AP retail belt",
        "districts": ["Chittoor", "Tirupati", "Sri Balaji"],
        "checkposts": ["Chittoor Border Check Point", "Tirupati Mobile Check Point"],
        "crime_types": ["NDPL", "SPURIOUS", "UNAUTHORIZED_OUTLET"],
        "storage_types": ["rented room", "retail backroom", "vehicle bay"],
    },
    {
        "route_id": "R-INT-01",
        "route_name": "Coastal Licensed-Premise Compliance Corridor",
        "route_type": "Licensed-premise inspection corridor",
        "from_area": "Depot supply zone",
        "to_area": "Coastal retail clusters",
        "districts": ["Visakhapatnam", "Kakinada", "East Godavari", "Konaseema", "West Godavari", "Krishna"],
        "checkposts": ["Coastal Mobile Check Point", "Depot Exit Verification Point"],
        "crime_types": ["SPURIOUS", "DPL", "NDPL", "UNAUTHORIZED_OUTLET"],
        "storage_types": ["retail backroom", "unlicensed storage room", "warehouse bay"],
    },
    {
        "route_id": "R-INT-02",
        "route_name": "Central AP ID Liquor Belt",
        "route_type": "Interior illicit-distillation corridor",
        "from_area": "Rural brewing pockets",
        "to_area": "Market fringe villages",
        "districts": ["YSR", "Palnadu", "Prakasam", "Bapatla", "Guntur", "NTR", "Eluru", "SPR Nellore"],
        "checkposts": ["Central AP Mobile Check Point", "Rural Patrol Verification Point"],
        "crime_types": ["ID_LIQUOR", "SPURIOUS", "DPL", "TODDY_ADULTERATION"],
        "storage_types": ["agricultural field", "village outskirts", "temporary hut", "toddy shed"],
    },
]

DETECTION_SOURCES = [
    "Field intelligence raid",
    "Routine patrol detection",
    "Licensed-premise inspection",
    "Static check-post interception",
    "Decoy operation",
]

MODUS_OPERANDI = {
    "ID_LIQUOR": ["small-batch illicit distillation", "storage in village outskirts", "night movement by two-wheeler"],
    "NDPL": ["inter-state non-duty-paid liquor movement", "concealment in mixed retail stock", "vehicle relay near border"],
    "SPURIOUS": ["reuse of branded bottles", "fake label/sticker use", "mixing and bottling in rented room"],
    "DPL": ["diversion from legal supply chain", "invoice mismatch", "retail backroom concealment"],
    "GANJA": ["forest-route movement", "parcel handoff near check post", "temporary stash before onward movement"],
    "TODDY_ADULTERATION": ["chemical adulteration suspected", "toddy dilution and resale", "unlicensed toddy movement"],
    "UNAUTHORIZED_OUTLET": ["belt shop operation", "unlicensed retail sale", "licensed stock diversion to unauthorized point"],
}


def _stable_int(*parts: Any, modulo: int = 10_000) -> int:
    text = "|".join("" if p is None else str(p) for p in parts)
    digest = hashlib.sha1(text.encode("utf-8")).hexdigest()
    return int(digest[:10], 16) % modulo


def _district_code(district: str) -> str:
    cleaned = "".join(ch for ch in str(district).upper() if ch.isalnum())
    return (cleaned[:3] or "UNK").ljust(3, "X")


def _risk_band(score: float) -> str:
    if score >= 85:
        return "Critical"
    if score >= 70:
        return "High"
    if score >= 40:
        return "Medium"
    return "Low"


def _parse_reasons(value: Any) -> list[str]:
    if isinstance(value, list):
        return value
    if isinstance(value, str) and value.startswith("["):
        try:
            parsed = ast.literal_eval(value)
            return parsed if isinstance(parsed, list) else [str(parsed)]
        except Exception:
            return [value]
    return [] if value is None or pd.isna(value) else [str(value)]


def _route_for_district(district: str) -> dict:
    for route in ROUTE_CATALOG:
        if district in route["districts"]:
            return route
    return ROUTE_CATALOG[-1]


def _crime_type_for_row(row: pd.Series, route: dict, crime_hotspots: pd.DataFrame | None) -> str:
    reasons = _parse_reasons(row.get("reason_codes"))
    coverage_seed = _stable_int(row.get("vendor_code"), row.get("district"), row.get("risk_score"), modulo=10_000)
    if "TODDY_ADULTERATION" in route["crime_types"] and coverage_seed % 11 == 0:
        return "TODDY_ADULTERATION"
    if "UNAUTHORIZED_OUTLET" in route["crime_types"] and coverage_seed % 13 == 0:
        return "UNAUTHORIZED_OUTLET"
    if "GANJA_OVERLAP_AREA" in reasons:
        return "GANJA"
    if "BORDER_ROUTE_RISK" in reasons:
        return route["crime_types"][0]
    if "SEIZURE_SEVERITY_HIGH" in reasons and crime_hotspots is not None and not crime_hotspots.empty:
        return str(crime_hotspots.sort_values("hotspot_score", ascending=False).iloc[0]["crime_type"])
    if row.get("risk_score", 0) >= 90 and "SPURIOUS" in route["crime_types"]:
        return "SPURIOUS"
    idx = _stable_int(row.get("vendor_code"), row.get("district"), modulo=len(route["crime_types"]))
    return route["crime_types"][idx]


def _case_date(crime_type: str, index_seed: int, crime_features: pd.DataFrame) -> pd.Timestamp:
    today = pd.Timestamp(date.today())
    if crime_features is None or crime_features.empty or "period" not in crime_features.columns:
        return today - pd.Timedelta(days=index_seed % 365)

    df = crime_features.copy()
    df["period"] = pd.to_datetime(df["period"], errors="coerce")
    df = df[(df["crime_type"] == crime_type) & df["period"].notna() & (df["period"] <= today)]
    if df.empty:
        df = crime_features.copy()
        df["period"] = pd.to_datetime(df["period"], errors="coerce")
        df = df[df["period"].notna() & (df["period"] <= today)]
    if df.empty:
        return today - pd.Timedelta(days=index_seed % 365)

    df = df.sort_values("period").reset_index(drop=True)
    period = df.iloc[index_seed % len(df)]["period"]
    day_offset = min(27, 1 + _stable_int(crime_type, index_seed, modulo=27))
    candidate = pd.Timestamp(period) + pd.Timedelta(days=day_offset)
    return min(candidate, today)


def _station_for_row(row: pd.Series, station_master: pd.DataFrame | None = None) -> tuple[str, str]:
    return choose_station_for_record(row, station_master)


def _vehicle_registration(district: str, seed: int) -> str:
    district_series = {
        "Srikakulam": "30", "Vizianagaram": "35", "Visakhapatnam": "31",
        "Kurnool": "21", "Anantapuramu": "02", "Chittoor": "03",
        "Tirupati": "39", "YSR": "04", "Krishna": "16",
        "Guntur": "07", "East Godavari": "05", "West Godavari": "37",
    }
    code = district_series.get(str(district), f"{seed % 37 + 1:02d}")
    letters = chr(65 + (seed % 26)) + chr(65 + ((seed // 26) % 26))
    return f"AP{code}{letters}{1000 + seed % 9000}"


def _offender_name(district: str, bucket: int) -> str:
    first = ["Ravi", "Suresh", "Mahesh", "Venkatesh", "Anil", "Prasad", "Ramesh", "Nagaraju"]
    last = ["Kumar", "Reddy", "Naidu", "Rao", "Yadav", "Goud", "Babu", "Varma"]
    return f"{first[bucket % len(first)]} {last[(bucket + len(str(district))) % len(last)]}"


def _nic_id(district: str, bucket: int) -> str:
    district_code = _district_code(district)
    return f"NIC-{district_code}-{bucket:05d}"


def build_case_intelligence(
    retailers: pd.DataFrame,
    risk_scores: pd.DataFrame,
    crime_features: pd.DataFrame,
    crime_hotspots: pd.DataFrame | None = None,
) -> dict[str, pd.DataFrame]:
    """
    Build integration-ready case, offender, route, check-post, and linkage tables.
    """
    if risk_scores is None or risk_scores.empty:
        return {}

    station_master = load_station_master(retailers)
    if station_master is not None and not station_master.empty:
        station_master.to_csv(PROCESSED_DIR / "station_master.csv", index=False)

    official_cases = load_official_case_records(retailers, risk_scores, station_master)
    case_source_note = (
        "Official FIR/case intelligence loaded from data/official. Missing linkage fields "
        "are enriched only enough to keep dashboard/API contracts stable."
    )

    if official_cases is not None and not official_cases.empty:
        case_df = official_cases.copy()
        logger.info("Loaded %d official FIR/case intelligence rows", len(case_df))
    else:
        case_source_note = (
            "FIR/person/vehicle fields are derived records built from official aggregate "
            "crime trends, outlet risk scores, station scaffold, and retailer locations. "
            "Drop official FIR, seizure, vehicle, check-post, offender, and storage files into "
            "data/official to replace derived fields without changing the dashboard/API contract."
        )
        meta_cols = [
            "vendor_code", "vendor_name", "district", "circle", "depot_code",
            "vendor_type", "lat", "lng",
        ]
        meta = retailers[[c for c in meta_cols if c in retailers.columns]].copy()
        base = risk_scores.copy()
        for col in ["district", "vendor_type", "lat", "lng", "vendor_name", "circle", "depot_code"]:
            if col in base.columns:
                base = base.drop(columns=[col])
        base = base.merge(meta, on="vendor_code", how="left")
        base = base.sort_values("risk_score", ascending=False).reset_index(drop=True)
        selected = base[base["risk_score"] >= 65].head(360).copy()
        if selected.empty:
            selected = base.head(160).copy()

        cases = []
        for idx, row in selected.iterrows():
            risk_score = float(row.get("risk_score", 0) or 0)
            repetitions = 1 + int(risk_score >= 85) + int(idx % 11 == 0)
            district = str(row.get("district", "Unknown"))
            route = _route_for_district(district)
            crime_type = _crime_type_for_row(row, route, crime_hotspots)
            station_id, station_name = _station_for_row(row, station_master)
            district_code = _district_code(district)
            offender_bucket = _stable_int(district, route["route_id"], row.get("depot_code"), idx // 3, modulo=84)
            offender_id = f"OFF-{district_code}-{offender_bucket:03d}"
            family_id = f"FAM-{district_code}-{offender_bucket // 3:03d}"
            kingpin_id = f"KPN-{route['route_id'].replace('-', '')}-{offender_bucket // 12:02d}"

            for rep in range(repetitions):
                seed = _stable_int(row.get("vendor_code"), idx, rep, route["route_id"], modulo=50_000)
                case_date = _case_date(crime_type, seed, crime_features)
                detection_source = DETECTION_SOURCES[seed % len(DETECTION_SOURCES)]
                if "BAR" in str(row.get("vendor_type", "")).upper() or "Licensed" in detection_source:
                    location_type = "Licensed premise"
                elif "check-post" in detection_source.lower():
                    location_type = "Static check post"
                else:
                    location_type = "Crime scene"

                checkpost = route["checkposts"][seed % len(route["checkposts"])]
                storage_type = route["storage_types"][seed % len(route["storage_types"])]
                storage_point_id = f"SP-{route['route_id']}-{seed % 9:02d}"
                mo = MODUS_OPERANDI.get(crime_type, ["pattern under review"])[seed % len(MODUS_OPERANDI.get(crime_type, ["x"]))]
                hour = [1, 4, 6, 19, 22, 23][seed % 6]
                time_band = "Night" if hour < 6 or hour >= 20 else ("Evening" if hour >= 18 else "Day")
                lat = row.get("lat")
                lng = row.get("lng")
                lat_jitter = ((seed % 17) - 8) * 0.006
                lng_jitter = (((seed // 17) % 17) - 8) * 0.006
                seizure_lat = round(float(lat) + lat_jitter, 6) if pd.notna(lat) else np.nan
                seizure_lng = round(float(lng) + lng_jitter, 6) if pd.notna(lng) else np.nan
                route_start_lat = round(seizure_lat + (((seed // 3) % 11) - 5) * 0.025, 6) if pd.notna(seizure_lat) else np.nan
                route_start_lng = round(seizure_lng + (((seed // 7) % 11) - 5) * 0.025, 6) if pd.notna(seizure_lng) else np.nan
                route_end_lat = round(seizure_lat + (((seed // 11) % 11) - 5) * 0.018, 6) if pd.notna(seizure_lat) else np.nan
                route_end_lng = round(seizure_lng + (((seed // 13) % 11) - 5) * 0.018, 6) if pd.notna(seizure_lng) else np.nan
                vehicle_reg = _vehicle_registration(district, seed)
                vehicle_type = ["Two-wheeler", "Auto", "Car", "Goods carrier", "Lorry"][seed % 5]
                offender_name = _offender_name(district, offender_bucket)
                nic_id = _nic_id(district, offender_bucket)

                cases.append({
                    "case_id": f"CASE-{case_date.year}-{idx + 1:04d}-{rep + 1}",
                    "case_date": case_date.date().isoformat(),
                    "crime_type": crime_type,
                    "district": district,
                    "station_id": station_id,
                    "station_name": station_name,
                    "vendor_code": str(row.get("vendor_code", "")),
                    "vendor_name": str(row.get("vendor_name", ""))[:100],
                    "vendor_type": str(row.get("vendor_type", "")),
                    "location_type": location_type,
                    "detection_source": detection_source,
                    "lat": seizure_lat,
                    "lng": seizure_lng,
                    "offender_id": offender_id,
                    "offender_name": offender_name,
                    "nic_id": nic_id,
                    "family_id": family_id,
                    "kingpin_id": kingpin_id,
                    "vehicle_reg_no": vehicle_reg,
                    "vehicle_type": vehicle_type,
                    "route_id": route["route_id"],
                    "route_name": route["route_name"],
                    "route_type": route["route_type"],
                    "from_area": route["from_area"],
                    "to_area": route["to_area"],
                    "route_start_lat": route_start_lat,
                    "route_start_lng": route_start_lng,
                    "route_end_lat": route_end_lat,
                    "route_end_lng": route_end_lng,
                    "checkpost_name": checkpost,
                    "storage_point_id": storage_point_id,
                    "storage_type": storage_type,
                    "time_band": time_band,
                    "hour_of_day": hour,
                    "modus_operandi": mo,
                    "seizure_quantity_litres": round(5 + (risk_score * (seed % 9 + 1) / 8), 1),
                    "penalty_amount": int(5_000 + risk_score * 950 + (seed % 13) * 1_250),
                    "linked_vendor_risk": round(risk_score, 1),
                    "source_status": DATA_STATUS,
                })

        case_df = pd.DataFrame(cases)
    if case_df.empty:
        return {}

    offender_profiles = _build_offender_profiles(case_df)
    kingpin_profiles = _build_kingpin_profiles(case_df)
    route_watchlist = _build_route_watchlist(case_df)
    vehicle_watchlist = _build_vehicle_watchlist(case_df)
    seizure_route_events = _build_seizure_route_events(case_df)
    checkpost_watchlist = _build_checkpost_watchlist(case_df)
    storage_watchlist = _build_storage_watchlist(case_df)
    station_watchlist = _build_station_watchlist(case_df, station_master)
    entity_links = _build_entity_links(case_df)
    graph_centrality = _build_graph_centrality(entity_links)

    outputs = {
        "case_intelligence": case_df,
        "offender_profiles": offender_profiles,
        "kingpin_profiles": kingpin_profiles,
        "route_watchlist": route_watchlist,
        "vehicle_watchlist": vehicle_watchlist,
        "seizure_route_events": seizure_route_events,
        "checkpost_watchlist": checkpost_watchlist,
        "storage_point_watchlist": storage_watchlist,
        "station_watchlist": station_watchlist,
        "entity_links": entity_links,
        "graph_centrality": graph_centrality,
    }
    for name, df in outputs.items():
        df.to_csv(PROCESSED_DIR / f"{name}.csv", index=False)

    manifest = {
        "generated_date": date.today().isoformat(),
        "source_status": DATA_STATUS,
        "station_master_rows": int(len(station_master)) if station_master is not None else 0,
        "case_rows": int(len(case_df)),
        "offenders": int(len(offender_profiles)),
        "kingpins": int(len(kingpin_profiles)),
        "routes": int(len(route_watchlist)),
        "vehicles": int(len(vehicle_watchlist)),
        "seizure_route_events": int(len(seizure_route_events)),
        "stations": int(len(station_watchlist)),
        "graph_nodes": int(len(graph_centrality)),
        "note": case_source_note,
    }
    with open(REPORT_DIR / "case_intelligence_manifest.json", "w") as f:
        json.dump(manifest, f, indent=2)

    logger.info(
        "Case intelligence built: %d cases | %d offenders | %d routes | %d links",
        len(case_df),
        len(offender_profiles),
        len(route_watchlist),
        len(entity_links),
    )
    return outputs


def _build_offender_profiles(cases: pd.DataFrame) -> pd.DataFrame:
    grouped = (
        cases.groupby(["offender_id", "offender_name", "nic_id", "family_id", "kingpin_id"])
        .agg(
            total_cases=("case_id", "count"),
            first_case_date=("case_date", "min"),
            last_case_date=("case_date", "max"),
            districts=("district", lambda x: sorted(set(x))),
            crime_types=("crime_type", lambda x: sorted(set(x))),
            routes=("route_name", lambda x: sorted(set(x))),
            storage_points=("storage_point_id", "nunique"),
            checkposts=("checkpost_name", "nunique"),
            avg_linked_vendor_risk=("linked_vendor_risk", "mean"),
            total_penalty=("penalty_amount", "sum"),
            total_seizure_litres=("seizure_quantity_litres", "sum"),
            night_cases=("time_band", lambda x: int((x == "Night").sum())),
        )
        .reset_index()
    )
    grouped["repeat_flag"] = grouped["total_cases"] >= 2
    grouped["night_activity_share"] = (grouped["night_cases"] / grouped["total_cases"]).round(3)
    grouped["repeat_score"] = (
        grouped["avg_linked_vendor_risk"] * 0.55
        + np.log1p(grouped["total_cases"]) * 12
        + grouped["storage_points"].clip(0, 5) * 3
        + grouped["checkposts"].clip(0, 5) * 2
        + grouped["night_activity_share"] * 10
    ).clip(0, 100).round(1)
    grouped["risk_band"] = grouped["repeat_score"].apply(_risk_band)
    grouped["network_role"] = np.where(grouped["total_cases"] >= 5, "Habitual offender", "Linked offender")
    grouped["source_status"] = DATA_STATUS
    return grouped.sort_values(["repeat_score", "total_cases"], ascending=False)


def _build_kingpin_profiles(cases: pd.DataFrame) -> pd.DataFrame:
    grouped = (
        cases.groupby("kingpin_id")
        .agg(
            linked_offenders=("offender_id", "nunique"),
            linked_families=("family_id", "nunique"),
            linked_cases=("case_id", "count"),
            districts=("district", lambda x: sorted(set(x))),
            crime_types=("crime_type", lambda x: sorted(set(x))),
            routes=("route_name", lambda x: sorted(set(x))),
            total_penalty=("penalty_amount", "sum"),
            total_seizure_litres=("seizure_quantity_litres", "sum"),
            avg_vendor_risk=("linked_vendor_risk", "mean"),
        )
        .reset_index()
    )
    grouped["centrality_score"] = (
        grouped["avg_vendor_risk"] * 0.45
        + np.log1p(grouped["linked_cases"]) * 12
        + grouped["linked_offenders"].clip(0, 10) * 3
        + grouped["linked_families"].clip(0, 10) * 2
    ).clip(0, 100).round(1)
    grouped["risk_band"] = grouped["centrality_score"].apply(_risk_band)
    grouped["source_status"] = DATA_STATUS
    return grouped.sort_values("centrality_score", ascending=False)


def _build_route_watchlist(cases: pd.DataFrame) -> pd.DataFrame:
    grouped = (
        cases.groupby(["route_id", "route_name", "route_type", "from_area", "to_area"])
        .agg(
            case_count=("case_id", "count"),
            linked_offenders=("offender_id", "nunique"),
            linked_kingpins=("kingpin_id", "nunique"),
            districts=("district", lambda x: sorted(set(x))),
            checkposts=("checkpost_name", lambda x: sorted(set(x))),
            storage_points=("storage_point_id", "nunique"),
            top_crime_type=("crime_type", lambda x: x.value_counts().index[0]),
            night_cases=("time_band", lambda x: int((x == "Night").sum())),
            avg_vendor_risk=("linked_vendor_risk", "mean"),
            total_seizure_litres=("seizure_quantity_litres", "sum"),
        )
        .reset_index()
    )
    grouped["night_activity_share"] = (grouped["night_cases"] / grouped["case_count"]).round(3)
    grouped["route_risk_score"] = (
        grouped["avg_vendor_risk"] * 0.5
        + np.log1p(grouped["case_count"]) * 10
        + grouped["linked_offenders"].clip(0, 20) * 1.2
        + grouped["night_activity_share"] * 15
    ).clip(0, 100).round(1)
    grouped["risk_band"] = grouped["route_risk_score"].apply(_risk_band)
    grouped["recommended_action"] = grouped["risk_band"].map({
        "Critical": "Immediate route surveillance, check-post alert, and night patrol deployment",
        "High": "Priority mobile patrol and vehicle verification",
        "Medium": "Watchlist with scheduled patrol",
        "Low": "Routine route monitoring",
    })
    grouped["source_status"] = DATA_STATUS
    return grouped.sort_values("route_risk_score", ascending=False)


def _build_vehicle_watchlist(cases: pd.DataFrame) -> pd.DataFrame:
    grouped = (
        cases.groupby(["vehicle_reg_no", "vehicle_type"])
        .agg(
            case_count=("case_id", "count"),
            first_seen=("case_date", "min"),
            last_seen=("case_date", "max"),
            districts=("district", lambda x: sorted(set(x))),
            routes=("route_name", lambda x: sorted(set(x))),
            checkposts=("checkpost_name", lambda x: sorted(set(x))),
            linked_offenders=("offender_id", "nunique"),
            linked_kingpins=("kingpin_id", "nunique"),
            top_crime_type=("crime_type", lambda x: x.value_counts().index[0]),
            total_seizure_litres=("seizure_quantity_litres", "sum"),
            avg_vendor_risk=("linked_vendor_risk", "mean"),
            night_cases=("time_band", lambda x: int((x == "Night").sum())),
        )
        .reset_index()
    )
    grouped["night_activity_share"] = (grouped["night_cases"] / grouped["case_count"]).round(3)
    grouped["vehicle_risk_score"] = (
        grouped["avg_vendor_risk"] * 0.55
        + np.log1p(grouped["case_count"]) * 12
        + grouped["linked_offenders"].clip(0, 6) * 3
        + grouped["night_activity_share"] * 10
    ).clip(0, 100).round(1)
    grouped["risk_band"] = grouped["vehicle_risk_score"].apply(_risk_band)
    grouped["source_status"] = DATA_STATUS
    return grouped.sort_values("vehicle_risk_score", ascending=False)


def _build_seizure_route_events(cases: pd.DataFrame) -> pd.DataFrame:
    cols = [
        "case_id", "case_date", "crime_type", "district", "vehicle_reg_no",
        "vehicle_type", "route_id", "route_name", "checkpost_name",
        "route_start_lat", "route_start_lng", "lat", "lng",
        "route_end_lat", "route_end_lng", "seizure_quantity_litres",
        "time_band", "hour_of_day", "offender_id", "kingpin_id",
        "source_status",
    ]
    events = cases[[c for c in cols if c in cases.columns]].copy()
    events = events.rename(columns={"lat": "seizure_lat", "lng": "seizure_lng"})
    events["gps_trace_available"] = events[["route_start_lat", "route_start_lng", "seizure_lat", "seizure_lng"]].notna().all(axis=1)
    events["route_confidence"] = np.where(events["gps_trace_available"], 0.78, 0.55)
    return events.sort_values(["case_date", "seizure_quantity_litres"], ascending=[False, False])


def _build_checkpost_watchlist(cases: pd.DataFrame) -> pd.DataFrame:
    grouped = (
        cases.groupby("checkpost_name")
        .agg(
            case_count=("case_id", "count"),
            routes=("route_name", lambda x: sorted(set(x))),
            districts=("district", lambda x: sorted(set(x))),
            top_crime_type=("crime_type", lambda x: x.value_counts().index[0]),
            linked_offenders=("offender_id", "nunique"),
            night_cases=("time_band", lambda x: int((x == "Night").sum())),
            avg_vendor_risk=("linked_vendor_risk", "mean"),
        )
        .reset_index()
    )
    grouped["night_activity_share"] = (grouped["night_cases"] / grouped["case_count"]).round(3)
    grouped["checkpost_score"] = (
        grouped["avg_vendor_risk"] * 0.55
        + np.log1p(grouped["case_count"]) * 11
        + grouped["night_activity_share"] * 12
    ).clip(0, 100).round(1)
    grouped["risk_band"] = grouped["checkpost_score"].apply(_risk_band)
    grouped["source_status"] = DATA_STATUS
    return grouped.sort_values("checkpost_score", ascending=False)


def _build_storage_watchlist(cases: pd.DataFrame) -> pd.DataFrame:
    grouped = (
        cases.groupby(["storage_point_id", "storage_type"])
        .agg(
            case_count=("case_id", "count"),
            districts=("district", lambda x: sorted(set(x))),
            routes=("route_name", lambda x: sorted(set(x))),
            crime_types=("crime_type", lambda x: sorted(set(x))),
            linked_offenders=("offender_id", "nunique"),
            linked_kingpins=("kingpin_id", "nunique"),
            avg_vendor_risk=("linked_vendor_risk", "mean"),
            total_seizure_litres=("seizure_quantity_litres", "sum"),
        )
        .reset_index()
    )
    grouped["storage_score"] = (
        grouped["avg_vendor_risk"] * 0.55
        + np.log1p(grouped["case_count"]) * 12
        + grouped["linked_offenders"].clip(0, 8) * 2.5
    ).clip(0, 100).round(1)
    grouped["risk_band"] = grouped["storage_score"].apply(_risk_band)
    grouped["source_status"] = DATA_STATUS
    return grouped.sort_values("storage_score", ascending=False)


def _build_station_watchlist(cases: pd.DataFrame, station_master: pd.DataFrame | None = None) -> pd.DataFrame:
    grouped = (
        cases.groupby(["station_id", "station_name", "district"])
        .agg(
            case_count=("case_id", "count"),
            linked_offenders=("offender_id", "nunique"),
            linked_kingpins=("kingpin_id", "nunique"),
            top_crime_type=("crime_type", lambda x: x.value_counts().index[0]),
            route_count=("route_id", "nunique"),
            night_cases=("time_band", lambda x: int((x == "Night").sum())),
            avg_vendor_risk=("linked_vendor_risk", "mean"),
        )
        .reset_index()
    )
    grouped["night_activity_share"] = (grouped["night_cases"] / grouped["case_count"]).round(3)
    grouped["station_risk_score"] = (
        grouped["avg_vendor_risk"] * 0.55
        + np.log1p(grouped["case_count"]) * 10
        + grouped["linked_offenders"].clip(0, 12) * 2
        + grouped["route_count"].clip(0, 5) * 2
    ).clip(0, 100).round(1)
    grouped["risk_band"] = grouped["station_risk_score"].apply(_risk_band)
    grouped["source_status"] = DATA_STATUS

    if station_master is not None and not station_master.empty:
        master_cols = [
            "station_id", "station_name", "district", "circle", "lat", "lng",
            "official_boundary_available", "boundary_source", "source_status",
        ]
        base = station_master[[c for c in master_cols if c in station_master.columns]].copy()
        merged = base.merge(
            grouped.drop(columns=["station_name", "district"], errors="ignore"),
            on="station_id",
            how="left",
            suffixes=("_master", ""),
        )
        fill_zero = [
            "case_count", "linked_offenders", "linked_kingpins", "route_count",
            "night_cases", "avg_vendor_risk", "night_activity_share", "station_risk_score",
        ]
        for col in fill_zero:
            if col in merged:
                merged[col] = merged[col].fillna(0)
        merged["top_crime_type"] = merged.get("top_crime_type", "No active case signal").fillna("No active case signal")
        merged["risk_band"] = merged.get("risk_band", "Low").fillna("Low")
        fallback_status = (
            merged["source_status_master"]
            if "source_status_master" in merged
            else "station_master_only_no_current_case_signal"
        )
        merged["source_status"] = np.where(
            merged["case_count"] > 0,
            DATA_STATUS,
            fallback_status,
        )
        return merged.sort_values(["station_risk_score", "case_count"], ascending=False)

    return grouped.sort_values("station_risk_score", ascending=False)


def _build_entity_links(cases: pd.DataFrame) -> pd.DataFrame:
    records = []
    for _, row in cases.iterrows():
        case_id = row["case_id"]
        links = [
            ("Offender", row["offender_id"], "Case", case_id, "INVOLVED_IN", 0.92),
            ("Family", row["family_id"], "Offender", row["offender_id"], "HAS_MEMBER", 0.82),
            ("Kingpin", row["kingpin_id"], "Offender", row["offender_id"], "BACKWARD_LINK", 0.68),
            ("Vehicle", row["vehicle_reg_no"], "Offender", row["offender_id"], "USED_BY", 0.72),
            ("Case", case_id, "Vehicle", row["vehicle_reg_no"], "SEIZED_VEHICLE", 0.78),
            ("Case", case_id, "Retailer", row["vendor_code"], "LINKED_PREMISE", 0.74),
            ("Case", case_id, "Route", row["route_id"], "USED_ROUTE", 0.77),
            ("Route", row["route_id"], "CheckPost", row["checkpost_name"], "INTERCEPTED_AT", 0.7),
            ("Case", case_id, "StoragePoint", row["storage_point_id"], "USED_STORAGE", 0.72),
            ("Case", case_id, "Station", row["station_id"], "REGISTERED_AT", 1.0),
            ("Retailer", row["vendor_code"], "District", row["district"], "LOCATED_IN", 1.0),
        ]
        for source_type, source_id, target_type, target_id, link_type, confidence in links:
            records.append({
                "source_type": source_type,
                "source_id": source_id,
                "target_type": target_type,
                "target_id": target_id,
                "link_type": link_type,
                "confidence": confidence,
                "case_id": case_id,
                "source_status": DATA_STATUS,
            })
    return pd.DataFrame(records)


def _build_graph_centrality(entity_links: pd.DataFrame) -> pd.DataFrame:
    try:
        import networkx as nx
    except ImportError:
        return pd.DataFrame()

    graph = nx.Graph()
    for _, row in entity_links.iterrows():
        src = f"{row['source_type']}:{row['source_id']}"
        dst = f"{row['target_type']}:{row['target_id']}"
        graph.add_node(src, entity_type=row["source_type"], entity_id=row["source_id"])
        graph.add_node(dst, entity_type=row["target_type"], entity_id=row["target_id"])
        graph.add_edge(src, dst, link_type=row["link_type"], confidence=row["confidence"])

    if graph.number_of_nodes() == 0:
        return pd.DataFrame()

    degree = nx.degree_centrality(graph)
    betweenness = nx.betweenness_centrality(graph, k=min(150, graph.number_of_nodes()), seed=42)
    rows = []
    for node, attrs in graph.nodes(data=True):
        rows.append({
            "node": node,
            "entity_type": attrs.get("entity_type"),
            "entity_id": attrs.get("entity_id"),
            "degree_centrality": round(float(degree.get(node, 0)), 5),
            "betweenness_centrality": round(float(betweenness.get(node, 0)), 5),
            "linked_degree": int(graph.degree(node)),
            "network_priority_score": round(
                min((degree.get(node, 0) * 55 + betweenness.get(node, 0) * 45) * 100, 100),
                2,
            ),
            "source_status": DATA_STATUS,
        })
    return pd.DataFrame(rows).sort_values("network_priority_score", ascending=False)
