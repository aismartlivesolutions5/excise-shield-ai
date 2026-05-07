from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

ROOT = Path(__file__).parents[3]
OFFICIAL_DIR = ROOT / "data" / "official"
GIS_DIR = OFFICIAL_DIR / "gis"
PROCESSED_DIR = ROOT / "data" / "processed"

TARGET_STATION_COUNT = 208
STATION_SCAFFOLD_STATUS = "station_scaffold_208_pending_official_station_master"
OFFICIAL_STATION_STATUS = "official_station_master"
OFFICIAL_CASE_STATUS = "official_fir_case_record"
PARTIAL_OFFICIAL_CASE_STATUS = "official_case_partial_pending_linkage_enrichment"

CRIME_TYPE_ALIASES = {
    "id": "ID_LIQUOR",
    "id liquor": "ID_LIQUOR",
    "illicit distilled liquor": "ID_LIQUOR",
    "natu sara": "ID_LIQUOR",
    "ndpl": "NDPL",
    "non duty paid liquor": "NDPL",
    "non-duty paid liquor": "NDPL",
    "spurious": "SPURIOUS",
    "spurious liquor": "SPURIOUS",
    "dpl": "DPL",
    "duty paid liquor": "DPL",
    "ganja": "GANJA",
    "toddy": "TODDY_ADULTERATION",
    "toddy adulteration": "TODDY_ADULTERATION",
    "adulterated toddy": "TODDY_ADULTERATION",
    "unauthorized outlet": "UNAUTHORIZED_OUTLET",
    "unauthorised outlet": "UNAUTHORIZED_OUTLET",
    "illegal outlet": "UNAUTHORIZED_OUTLET",
    "belt shop": "UNAUTHORIZED_OUTLET",
}

STATION_ALIASES = {
    "station_id": ["station_id", "station_code", "excise_station_id", "excise_station_code", "stationcode"],
    "station_name": ["station_name", "excise_station_name", "station", "stationname"],
    "district": ["district", "district_name", "districtname"],
    "circle": ["circle", "circle_name", "range", "mandal"],
    "lat": ["lat", "latitude", "station_lat", "station_latitude"],
    "lng": ["lng", "lon", "long", "longitude", "station_lng", "station_longitude"],
}

CASE_ALIASES = {
    "case_id": ["case_id", "fir_id", "fir_no", "fir_number", "crime_no", "cr_no", "case_number"],
    "case_date": ["case_date", "fir_date", "detection_date", "raid_date", "inspection_date", "date"],
    "crime_type": ["crime_type", "offence_type", "offense_type", "violation_type", "category"],
    "district": ["district", "district_name", "districtname"],
    "station_id": ["station_id", "station_code", "excise_station_id"],
    "station_name": ["station_name", "station", "excise_station_name"],
    "vendor_code": ["vendor_code", "vendor_id", "retailer_code", "shop_code", "licensee_code"],
    "vendor_name": ["vendor_name", "retailer_name", "shop_name", "licensee_name"],
    "vendor_type": ["vendor_type", "shop_type", "premise_type"],
    "location_type": ["location_type", "place_type", "scene_type"],
    "detection_source": ["detection_source", "source", "raid_source", "inspection_type"],
    "lat": ["lat", "latitude", "crime_lat", "crime_latitude"],
    "lng": ["lng", "lon", "long", "longitude", "crime_lng", "crime_longitude"],
    "offender_id": ["offender_id", "accused_id", "person_id", "accused_code"],
    "offender_name": ["offender_name", "accused_name", "person_name", "name"],
    "nic_id": ["nic_id", "aadhaar_hash", "id_no", "person_identity", "accused_identity"],
    "family_id": ["family_id", "family_code", "household_id"],
    "kingpin_id": ["kingpin_id", "network_id", "gang_id", "supplier_id"],
    "vehicle_reg_no": ["vehicle_reg_no", "vehicle_no", "registration_no", "vehicle_number"],
    "vehicle_type": ["vehicle_type", "vehicle_class"],
    "route_id": ["route_id", "corridor_id"],
    "route_name": ["route_name", "corridor_name", "movement_route"],
    "route_type": ["route_type", "corridor_type"],
    "from_area": ["from_area", "source_area", "origin"],
    "to_area": ["to_area", "destination_area", "destination"],
    "route_start_lat": ["route_start_lat", "origin_lat"],
    "route_start_lng": ["route_start_lng", "origin_lng", "origin_longitude"],
    "route_end_lat": ["route_end_lat", "destination_lat"],
    "route_end_lng": ["route_end_lng", "destination_lng", "destination_longitude"],
    "checkpost_name": ["checkpost_name", "check_post", "checkpost", "interception_point"],
    "storage_point_id": ["storage_point_id", "storage_id", "stash_id", "warehouse_id"],
    "storage_type": ["storage_type", "stash_type", "storage_location_type"],
    "time_band": ["time_band", "time_of_day"],
    "hour_of_day": ["hour_of_day", "hour"],
    "modus_operandi": ["modus_operandi", "mo", "method", "case_brief"],
    "seizure_quantity_litres": ["seizure_quantity_litres", "quantity_litres", "seized_litres", "liquor_litres"],
    "penalty_amount": ["penalty_amount", "penalty", "fine_amount"],
}

OFFICIAL_TABLE_CANDIDATES = {
    "station_master": [
        "station_master.csv",
        "station_master.xlsx",
        "excise_station_master.csv",
        "excise_station_master.xlsx",
        "official_station_master.csv",
        "official_station_master.xlsx",
    ],
    "case_intelligence": [
        "fir_case_intelligence.csv",
        "fir_case_intelligence.xlsx",
        "official_fir_cases.csv",
        "official_fir_cases.xlsx",
        "case_intelligence_official.csv",
        "case_intelligence_official.xlsx",
    ],
}

OFFICIAL_GIS_LAYERS = {
    "district_boundary": [
        "ap_district_boundaries.geojson",
        "district_boundaries.geojson",
        "districts.geojson",
    ],
    "station_boundary": [
        "excise_station_boundaries.geojson",
        "station_boundaries.geojson",
        "stations.geojson",
    ],
    "checkpost": [
        "checkposts.geojson",
        "check_posts.geojson",
    ],
    "route_polyline": [
        "routes.geojson",
        "route_polylines.geojson",
    ],
    "storage_point": [
        "storage_points.geojson",
        "storage.geojson",
    ],
}


def _slug(value: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(value or "").strip().lower()).strip("_")


def _stable_int(*parts: Any, modulo: int = 10_000) -> int:
    text = "|".join("" if p is None else str(p) for p in parts)
    digest = hashlib.sha1(text.encode("utf-8")).hexdigest()
    return int(digest[:10], 16) % modulo


def _district_code(district: str) -> str:
    cleaned = "".join(ch for ch in str(district).upper() if ch.isalnum())
    return (cleaned[:3] or "UNK").ljust(3, "X")


def _read_table_from_candidates(kind: str) -> tuple[pd.DataFrame, Path | None]:
    OFFICIAL_DIR.mkdir(parents=True, exist_ok=True)
    for name in OFFICIAL_TABLE_CANDIDATES[kind]:
        path = OFFICIAL_DIR / name
        if not path.exists():
            continue
        if path.suffix.lower() == ".csv":
            return pd.read_csv(path), path
        if path.suffix.lower() in {".xlsx", ".xls"}:
            return pd.read_excel(path), path
    return pd.DataFrame(), None


def _apply_aliases(df: pd.DataFrame, aliases: dict[str, list[str]]) -> pd.DataFrame:
    if df.empty:
        return df
    lookup = {_slug(col): col for col in df.columns}
    rename: dict[str, str] = {}
    for target, candidates in aliases.items():
        if target in df.columns:
            continue
        for candidate in candidates:
            source = lookup.get(_slug(candidate))
            if source:
                rename[source] = target
                break
    return df.rename(columns=rename)


def _clean_text(value: Any, fallback: str = "") -> str:
    if value is None or pd.isna(value):
        return fallback
    text = str(value).strip()
    return fallback if text.lower() in {"", "nan", "none", "nat"} else text


def _to_number(value: Any) -> float:
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return np.nan
    return parsed if np.isfinite(parsed) else np.nan


def normalize_crime_type(value: Any) -> str:
    text = _clean_text(value, "UNKNOWN")
    key = re.sub(r"[_/-]+", " ", text).lower().strip()
    return CRIME_TYPE_ALIASES.get(key, text.upper().replace(" ", "_").replace("-", "_"))


def load_station_master(retailers: pd.DataFrame | None) -> pd.DataFrame:
    official, source_path = _read_table_from_candidates("station_master")
    if not official.empty:
        station_master = _apply_aliases(official.copy(), STATION_ALIASES)
        station_master = station_master.reset_index(drop=True)
        if "station_id" not in station_master:
            station_master["station_id"] = [f"AP-ES-{idx + 1:03d}" for idx in range(len(station_master))]
        if "station_name" not in station_master:
            station_master["station_name"] = station_master["station_id"].map(lambda value: f"{value} Excise Station")
        if "district" not in station_master:
            station_master["district"] = "Pending official district"
        for col in ["circle", "lat", "lng"]:
            if col not in station_master:
                station_master[col] = np.nan
        station_master["lat"] = station_master["lat"].map(_to_number)
        station_master["lng"] = station_master["lng"].map(_to_number)
        station_master["source_status"] = OFFICIAL_STATION_STATUS
        station_master["official_boundary_available"] = False
        station_master["boundary_source"] = f"official_table:{source_path.name if source_path else 'station_master'}"
        return station_master[
            [
                "station_id", "station_name", "district", "circle", "lat", "lng",
                "official_boundary_available", "boundary_source", "source_status",
            ]
        ].drop_duplicates("station_id")

    return build_station_scaffold(retailers)


def build_station_scaffold(retailers: pd.DataFrame | None, target_count: int = TARGET_STATION_COUNT) -> pd.DataFrame:
    if retailers is None or retailers.empty or "district" not in retailers.columns:
        districts = pd.Series({"State HQ": target_count})
        clean_retailers = pd.DataFrame()
    else:
        clean_retailers = retailers.copy()
        clean_retailers["district"] = clean_retailers["district"].fillna("Unknown").astype(str)
        districts = clean_retailers.groupby("district").size().sort_values(ascending=False)

    raw_alloc = (districts / districts.sum() * target_count).fillna(0)
    allocation = raw_alloc.map(np.floor).astype(int).clip(lower=1)
    fractions = (raw_alloc - np.floor(raw_alloc)).sort_values(ascending=False)
    while int(allocation.sum()) < target_count:
        allocation.loc[fractions.index[(int(allocation.sum()) - target_count) % len(fractions)]] += 1
    while int(allocation.sum()) > target_count:
        eligible = allocation[allocation > 1].sort_values(ascending=False)
        if eligible.empty:
            break
        allocation.loc[eligible.index[0]] -= 1

    rows = []
    seq = 1
    for district, station_count in allocation.sort_index().items():
        district_rows = clean_retailers[clean_retailers["district"] == district] if not clean_retailers.empty else pd.DataFrame()
        circles = []
        if "circle" in district_rows.columns:
            circles = [
                _clean_text(value)
                for value in sorted(district_rows["circle"].dropna().astype(str).unique())
                if _clean_text(value)
            ]
        lat_center = _to_number(district_rows["lat"].mean()) if "lat" in district_rows.columns and not district_rows.empty else np.nan
        lng_center = _to_number(district_rows["lng"].mean()) if "lng" in district_rows.columns and not district_rows.empty else np.nan
        if pd.isna(lat_center):
            lat_center = 15.9129
        if pd.isna(lng_center):
            lng_center = 79.7400
        for idx in range(int(station_count)):
            circle = circles[idx % len(circles)] if circles else ""
            angle = (_stable_int(district, idx, modulo=360) / 57.2958)
            radius = 0.018 + (idx % 5) * 0.006
            station_name = f"{circle} Excise Station" if circle else f"{district} Excise Station {idx + 1:02d}"
            rows.append(
                {
                    "station_id": f"AP-ES-{seq:03d}",
                    "station_name": station_name,
                    "district": district,
                    "circle": circle,
                    "lat": round(float(lat_center + np.sin(angle) * radius), 6),
                    "lng": round(float(lng_center + np.cos(angle) * radius), 6),
                    "official_boundary_available": False,
                    "boundary_source": "centroid_scaffold_from_retailer_locations",
                    "source_status": STATION_SCAFFOLD_STATUS,
                }
            )
            seq += 1
    return pd.DataFrame(rows).head(target_count)


def choose_station_for_record(row: pd.Series, station_master: pd.DataFrame | None) -> tuple[str, str]:
    district = _clean_text(row.get("district"), "Unknown")
    if station_master is not None and not station_master.empty:
        candidates = station_master[station_master["district"].astype(str) == district]
        if candidates.empty:
            candidates = station_master
        index = _stable_int(row.get("circle"), row.get("vendor_code"), district, modulo=len(candidates))
        selected = candidates.reset_index(drop=True).iloc[index]
        return str(selected["station_id"]), str(selected["station_name"])
    code = _district_code(district)
    return f"AP-ES-{_stable_int(row.get('circle'), row.get('vendor_code'), district, modulo=TARGET_STATION_COUNT) + 1:03d}", f"{district} Excise Station"


def load_official_case_records(
    retailers: pd.DataFrame | None,
    risk_scores: pd.DataFrame | None,
    station_master: pd.DataFrame | None,
) -> pd.DataFrame:
    raw, source_path = _read_table_from_candidates("case_intelligence")
    if raw.empty:
        return pd.DataFrame()

    df = _apply_aliases(raw.copy(), CASE_ALIASES).reset_index(drop=True)
    if "case_id" not in df:
        df["case_id"] = [f"OFFICIAL-CASE-{idx + 1:06d}" for idx in range(len(df))]
    if "case_date" not in df:
        df["case_date"] = pd.Timestamp.today().date().isoformat()
    df["case_date"] = pd.to_datetime(df["case_date"], errors="coerce").dt.date.astype(str)
    df["crime_type"] = df.get("crime_type", "UNKNOWN").map(normalize_crime_type)

    if retailers is not None and not retailers.empty and "vendor_code" in df.columns:
        meta_cols = [
            col for col in ["vendor_code", "vendor_name", "district", "circle", "vendor_type", "lat", "lng"]
            if col in retailers.columns
        ]
        df = df.merge(retailers[meta_cols].drop_duplicates("vendor_code"), on="vendor_code", how="left", suffixes=("", "_retailer"))
        for col in ["vendor_name", "district", "circle", "vendor_type", "lat", "lng"]:
            alt = f"{col}_retailer"
            if alt in df.columns:
                if col in df.columns:
                    df[col] = df[col].where(df[col].notna(), df[alt])
                else:
                    df[col] = df[alt]
                df = df.drop(columns=[alt])

    if risk_scores is not None and not risk_scores.empty and "vendor_code" in df.columns and "linked_vendor_risk" not in df:
        risk_lookup = risk_scores[["vendor_code", "risk_score"]].drop_duplicates("vendor_code")
        df = df.merge(risk_lookup, on="vendor_code", how="left")
        df["linked_vendor_risk"] = df["risk_score"]
        df = df.drop(columns=["risk_score"])

    required_defaults = {
        "district": "Unknown",
        "station_id": "",
        "station_name": "",
        "vendor_code": "",
        "vendor_name": "",
        "vendor_type": "",
        "location_type": "Crime scene",
        "detection_source": "Official FIR / inspection record",
        "lat": np.nan,
        "lng": np.nan,
        "offender_name": "",
        "nic_id": "",
        "family_id": "",
        "kingpin_id": "",
        "vehicle_reg_no": "",
        "vehicle_type": "",
        "route_id": "",
        "route_name": "",
        "route_type": "",
        "from_area": "",
        "to_area": "",
        "route_start_lat": np.nan,
        "route_start_lng": np.nan,
        "route_end_lat": np.nan,
        "route_end_lng": np.nan,
        "checkpost_name": "",
        "storage_point_id": "",
        "storage_type": "",
        "time_band": "",
        "hour_of_day": np.nan,
        "modus_operandi": "",
        "seizure_quantity_litres": 0,
        "penalty_amount": 0,
        "linked_vendor_risk": 55,
    }
    for col, default in required_defaults.items():
        if col not in df:
            df[col] = default

    for index, row in df.iterrows():
        if not _clean_text(row.get("station_id")) or not _clean_text(row.get("station_name")):
            station_id, station_name = choose_station_for_record(row, station_master)
            df.loc[index, "station_id"] = station_id
            df.loc[index, "station_name"] = station_name
        district_code = _district_code(_clean_text(row.get("district"), "Unknown"))
        if not _clean_text(row.get("offender_id")):
            seed = _stable_int(row.get("offender_name"), row.get("case_id"), row.get("district"), modulo=99_999)
            df.loc[index, "offender_id"] = f"OFF-{district_code}-{seed:05d}" if _clean_text(row.get("offender_name")) else "OFFICIAL-OFFENDER-PENDING"
        if not _clean_text(row.get("family_id")):
            df.loc[index, "family_id"] = f"FAM-{district_code}-{_stable_int(row.get('offender_id'), modulo=999):03d}"
        if not _clean_text(row.get("kingpin_id")):
            df.loc[index, "kingpin_id"] = f"KPN-{district_code}-PENDING"
        if not _clean_text(row.get("route_id")):
            df.loc[index, "route_id"] = f"ROUTE-{district_code}-PENDING"
        if not _clean_text(row.get("route_name")):
            df.loc[index, "route_name"] = "Official route pending"
        if not _clean_text(row.get("checkpost_name")):
            df.loc[index, "checkpost_name"] = "Official check-post pending"
        if not _clean_text(row.get("storage_point_id")):
            df.loc[index, "storage_point_id"] = f"SP-{district_code}-PENDING"
        if not _clean_text(row.get("storage_type")):
            df.loc[index, "storage_type"] = "Official storage type pending"
        if not _clean_text(row.get("time_band")):
            df.loc[index, "time_band"] = "Pending"
        if not _clean_text(row.get("modus_operandi")):
            df.loc[index, "modus_operandi"] = "Official FIR details pending structured MO entry"

    numeric_cols = [
        "lat", "lng", "route_start_lat", "route_start_lng", "route_end_lat", "route_end_lng",
        "hour_of_day", "seizure_quantity_litres", "penalty_amount", "linked_vendor_risk",
    ]
    for col in numeric_cols:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    complete_linkage = df[["offender_id", "vehicle_reg_no", "route_id", "storage_point_id"]].replace("", np.nan).notna().all(axis=1)
    df["source_status"] = np.where(complete_linkage, OFFICIAL_CASE_STATUS, PARTIAL_OFFICIAL_CASE_STATUS)
    df["source_file"] = source_path.name if source_path else "official_case_intelligence"

    columns = list(dict.fromkeys([
        "case_id", "case_date", "crime_type", "district", "station_id", "station_name",
        "vendor_code", "vendor_name", "vendor_type", "location_type", "detection_source",
        "lat", "lng", "offender_id", "offender_name", "nic_id", "family_id", "kingpin_id",
        "vehicle_reg_no", "vehicle_type", "route_id", "route_name", "route_type", "from_area",
        "to_area", "route_start_lat", "route_start_lng", "route_end_lat", "route_end_lng",
        "checkpost_name", "storage_point_id", "storage_type", "time_band", "hour_of_day",
        "modus_operandi", "seizure_quantity_litres", "penalty_amount", "linked_vendor_risk",
        "source_status", "source_file",
    ]))
    return df[columns]


def load_official_gis_features() -> tuple[list[dict], list[str], list[str]]:
    features: list[dict] = []
    loaded: list[str] = []
    expected = [name for names in OFFICIAL_GIS_LAYERS.values() for name in names]
    for layer, names in OFFICIAL_GIS_LAYERS.items():
        for name in names:
            path = GIS_DIR / name
            if not path.exists():
                continue
            with open(path, encoding="utf-8") as f:
                payload = json.load(f)
            raw_features = payload.get("features", []) if payload.get("type") == "FeatureCollection" else [payload]
            for feature in raw_features:
                props = dict(feature.get("properties") or {})
                props.setdefault("layer", layer)
                props["source_status"] = "official_gis_layer"
                props["source_file"] = name
                features.append(
                    {
                        "type": "Feature",
                        "geometry": feature.get("geometry"),
                        "properties": props,
                    }
                )
            loaded.append(name)
            break
    return features, loaded, expected


def official_source_registry() -> list[dict]:
    rows = []
    for kind, candidates in OFFICIAL_TABLE_CANDIDATES.items():
        present = [name for name in candidates if (OFFICIAL_DIR / name).exists()]
        rows.append(
            {
                "source_type": kind,
                "status": "connected" if present else "template_pending",
                "loaded_files": present,
                "accepted_files": candidates,
            }
        )
    for layer, candidates in OFFICIAL_GIS_LAYERS.items():
        present = [name for name in candidates if (GIS_DIR / name).exists()]
        rows.append(
            {
                "source_type": f"gis_{layer}",
                "status": "connected" if present else "template_pending",
                "loaded_files": present,
                "accepted_files": [f"gis/{name}" for name in candidates],
            }
        )
    return rows
