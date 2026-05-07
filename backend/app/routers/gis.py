from __future__ import annotations

from math import isfinite
from typing import Iterable

import pandas as pd
from fastapi import APIRouter

from backend.app.db import database
from backend.app.services.official_sources import load_official_gis_features

router = APIRouter(prefix="/api/v1/gis", tags=["gis"])


def _num(value) -> float | None:
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return None
    return parsed if isfinite(parsed) else None


def _clean_props(props: dict) -> dict:
    clean = {}
    for key, value in props.items():
        if pd.isna(value):
            clean[key] = ""
        elif isinstance(value, (int, float, str, bool, list, dict)):
            clean[key] = value
        else:
            clean[key] = str(value)
    return clean


def _feature(geometry: dict, properties: dict) -> dict:
    return {
        "type": "Feature",
        "geometry": geometry,
        "properties": _clean_props(properties),
    }


def _point_feature(lng: float, lat: float, properties: dict) -> dict:
    return _feature({"type": "Point", "coordinates": [lng, lat]}, properties)


def _cross(origin: tuple[float, float], a: tuple[float, float], b: tuple[float, float]) -> float:
    return (a[0] - origin[0]) * (b[1] - origin[1]) - (a[1] - origin[1]) * (b[0] - origin[0])


def _hull(points: Iterable[tuple[float, float]]) -> list[list[float]]:
    coords = sorted(set(points))
    if len(coords) <= 1:
        return [[lng, lat] for lng, lat in coords]

    lower: list[tuple[float, float]] = []
    for point in coords:
        while len(lower) >= 2 and _cross(lower[-2], lower[-1], point) <= 0:
            lower.pop()
        lower.append(point)

    upper: list[tuple[float, float]] = []
    for point in reversed(coords):
        while len(upper) >= 2 and _cross(upper[-2], upper[-1], point) <= 0:
            upper.pop()
        upper.append(point)

    ring = lower[:-1] + upper[:-1]
    if ring and ring[0] != ring[-1]:
        ring.append(ring[0])
    return [[lng, lat] for lng, lat in ring]


def _zone_feature(rows: pd.DataFrame, layer: str, name: str, props: dict) -> dict | None:
    coords: list[tuple[float, float]] = []
    for _, row in rows.iterrows():
        lat = _num(row.get("lat"))
        lng = _num(row.get("lng"))
        if lat is not None and lng is not None:
            coords.append((lng, lat))
    if not coords:
        return None
    if len(set(coords)) < 3:
        lng = sum(point[0] for point in coords) / len(coords)
        lat = sum(point[1] for point in coords) / len(coords)
        return _point_feature(lng, lat, {**props, "layer": layer, "name": name, "point_count": len(coords)})
    return _feature(
        {"type": "Polygon", "coordinates": [_hull(coords)]},
        {**props, "layer": layer, "name": name, "point_count": len(coords)},
    )


@router.get("/layers")
def gis_layers():
    """Return GeoJSON layers for AP enforcement GIS rendering."""
    risk = database.get_risk_scores()
    cases = database.get_case_intelligence()
    seizure = database.get_seizure_route_events()
    routes = database.get_route_watchlist()
    stations = database.get_station_watchlist()
    station_master = database.get_station_master()

    features: list[dict] = []
    official_features, loaded_official_layers, expected_official_layers = load_official_gis_features()
    features.extend(official_features)
    has_official_station_boundary = any(
        feature.get("properties", {}).get("layer") == "station_boundary"
        for feature in official_features
    )
    has_official_district_boundary = any(
        feature.get("properties", {}).get("layer") == "district_boundary"
        for feature in official_features
    )

    if not has_official_district_boundary and risk is not None and not risk.empty and {"lat", "lng"}.issubset(risk.columns):
        outline = _zone_feature(
            risk.dropna(subset=["lat", "lng"]),
            "state_outline",
            "Andhra Pradesh enforcement coordinate extent",
            {"risk_band": "", "risk_score": ""},
        )
        if outline:
            features.append(outline)

        for district, group in risk.groupby("district"):
            feature = _zone_feature(
                group,
                "district_zone",
                str(district),
                {
                    "district": str(district),
                    "risk_score": round(float(group["risk_score"].mean()), 2) if "risk_score" in group else "",
                    "risk_band": str(group["risk_band"].mode().iloc[0]) if "risk_band" in group and not group["risk_band"].mode().empty else "",
                },
            )
            if feature:
                features.append(feature)

    if not has_official_station_boundary:
        station_rows = stations if stations is not None and not stations.empty else station_master
        if station_rows is not None and not station_rows.empty and {"lat", "lng", "station_name"}.issubset(station_rows.columns):
            for _, row in station_rows.iterrows():
                lat = _num(row.get("lat"))
                lng = _num(row.get("lng"))
                if lat is None or lng is None:
                    continue
                features.append(
                    _point_feature(
                        lng,
                        lat,
                        {
                            "layer": "station_zone",
                            "station_id": str(row.get("station_id", "")),
                            "station_name": str(row.get("station_name", "")),
                            "district": str(row.get("district", "")),
                            "case_count": int(row.get("case_count", 0) or 0),
                            "risk_score": round(float(row.get("station_risk_score", 0) or 0), 2),
                            "risk_band": str(row.get("risk_band", "Low")),
                            "top_crime_type": str(row.get("top_crime_type", "No active case signal")),
                            "source_status": str(row.get("source_status", "station_scaffold_208_pending_official_station_master")),
                        },
                    )
                )
        elif cases is not None and not cases.empty and {"lat", "lng", "station_name"}.issubset(cases.columns):
            station_counts = cases.groupby("station_name").size().sort_values(ascending=False).index
            for station in station_counts:
                group = cases[cases["station_name"] == station]
                feature = _zone_feature(
                    group,
                    "station_zone",
                    str(station),
                    {
                        "station_name": str(station),
                        "district": str(group["district"].mode().iloc[0]) if "district" in group and not group["district"].mode().empty else "",
                        "case_count": int(len(group)),
                        "top_crime_type": str(group["crime_type"].mode().iloc[0]) if "crime_type" in group and not group["crime_type"].mode().empty else "",
                    },
                )
                if feature:
                    features.append(feature)

    route_risk = {}
    if routes is not None and not routes.empty:
        for _, row in routes.iterrows():
            route_risk[str(row.get("route_id"))] = row.to_dict()

    if seizure is not None and not seizure.empty:
        for route_id, group in seizure.groupby("route_id"):
            start_lat = _num(group["route_start_lat"].mean())
            start_lng = _num(group["route_start_lng"].mean())
            mid_lat = _num(group["seizure_lat"].mean())
            mid_lng = _num(group["seizure_lng"].mean())
            end_lat = _num(group["route_end_lat"].mean())
            end_lng = _num(group["route_end_lng"].mean())
            if None not in [start_lat, start_lng, mid_lat, mid_lng, end_lat, end_lng]:
                risk_row = route_risk.get(str(route_id), {})
                features.append(
                    _feature(
                        {
                            "type": "LineString",
                            "coordinates": [[start_lng, start_lat], [mid_lng, mid_lat], [end_lng, end_lat]],
                        },
                        {
                            "layer": "route_polyline",
                            "route_id": str(route_id),
                            "route_name": str(group["route_name"].mode().iloc[0]) if "route_name" in group and not group["route_name"].mode().empty else str(route_id),
                            "case_count": int(len(group)),
                            "risk_score": round(float(risk_row.get("route_risk_score", group["seizure_quantity_litres"].sum() / 80)), 2),
                            "risk_band": str(risk_row.get("risk_band", "High")),
                            "top_crime_type": str(group["crime_type"].mode().iloc[0]) if "crime_type" in group and not group["crime_type"].mode().empty else "",
                        },
                    )
                )

        for checkpost, group in seizure.groupby("checkpost_name"):
            lat = _num(group["route_start_lat"].mean())
            lng = _num(group["route_start_lng"].mean())
            if lat is not None and lng is not None:
                features.append(
                    _point_feature(
                        lng,
                        lat,
                        {
                            "layer": "checkpost",
                            "checkpost_name": str(checkpost),
                            "case_count": int(len(group)),
                            "top_crime_type": str(group["crime_type"].mode().iloc[0]) if not group["crime_type"].mode().empty else "",
                        },
                    )
                )

    if cases is not None and not cases.empty and {"storage_point_id", "lat", "lng"}.issubset(cases.columns):
        storage_counts = cases.groupby("storage_point_id").size().sort_values(ascending=False).head(80).index
        for storage_id in storage_counts:
            group = cases[cases["storage_point_id"] == storage_id]
            lat = _num(group["lat"].mean())
            lng = _num(group["lng"].mean())
            if lat is not None and lng is not None:
                features.append(
                    _point_feature(
                        lng,
                        lat,
                        {
                            "layer": "storage_point",
                            "storage_point_id": str(storage_id),
                            "storage_type": str(group["storage_type"].mode().iloc[0]) if "storage_type" in group and not group["storage_type"].mode().empty else "",
                            "case_count": int(len(group)),
                            "top_crime_type": str(group["crime_type"].mode().iloc[0]) if "crime_type" in group and not group["crime_type"].mode().empty else "",
                        },
                    )
                )

    return {
        "type": "FeatureCollection",
        "features": features,
        "source_status": "official_gis_loaded" if loaded_official_layers else "generated_from_supplied_coordinates_pending_official_ap_shapefile",
        "official_layers_loaded": loaded_official_layers,
        "official_layers_expected": expected_official_layers,
        "station_boundary_status": "official" if has_official_station_boundary else "station_centroid_scaffold_pending_official_boundaries",
    }
