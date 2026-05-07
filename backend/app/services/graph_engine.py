"""
Graph/linkage engine: repeat offender and entity network analysis.
Schema-ready module — connects when FIR/offender data is available.
Currently generates demo data based on available retailer + sales patterns.
"""
import logging
from pathlib import Path
import pandas as pd
import numpy as np

logger = logging.getLogger(__name__)
PROCESSED_DIR = Path(__file__).parents[3] / "data" / "processed"


def build_repeat_entity_profiles(
    retailers: pd.DataFrame,
    risk_scores: pd.DataFrame,
    offender_profiles: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """
    Identify repeat-risk entities.
    Uses offender/case intelligence when available; falls back to depot/circle
    clustering when FIR-level fields have not been generated or integrated.
    """
    if offender_profiles is not None and not offender_profiles.empty:
        profiles = offender_profiles.copy()
        if "repeat_flag" in profiles.columns:
            profiles = profiles[profiles["repeat_flag"].astype(bool)].copy()
        if profiles.empty:
            profiles = offender_profiles.copy()

        profiles["linked_count"] = profiles.get("total_cases", 0)
        profiles["avg_risk"] = profiles.get("avg_linked_vendor_risk", 0)
        profiles["max_risk"] = profiles.get("repeat_score", 0)
        profiles["network_risk"] = profiles.get("repeat_score", 0)
        profiles["entity_type"] = "Offender"
        profiles["entity_id"] = profiles["offender_id"]
        profiles["data_source"] = "case_intelligence"
        profiles = profiles.sort_values("network_risk", ascending=False)

        out = PROCESSED_DIR / "repeat_entity_profiles.csv"
        profiles.to_csv(out, index=False)
        logger.info("Repeat offender profiles: %d offender networks identified", len(profiles))
        return profiles

    high_risk = risk_scores[risk_scores["risk_band"].isin(["High", "Critical"])].copy()

    if "vendor_code" not in retailers.columns:
        return pd.DataFrame()

    # Drop district from high_risk to avoid suffix conflicts
    hr_clean = high_risk.drop(columns=["district", "vendor_type", "lat", "lng"], errors="ignore")
    ret_cols = [c for c in ["vendor_code", "vendor_name", "district", "circle",
                             "depot_code", "vendor_type", "lat", "lng"]
                if c in retailers.columns]
    merged = hr_clean.merge(retailers[ret_cols], on="vendor_code", how="left")

    # Use depot_code if available, else circle, else district as grouping key
    group_col = next((c for c in ["depot_code", "circle", "district"] if c in merged.columns), None)
    if group_col is None:
        return pd.DataFrame()

    # Group by depot — vendors in same depot form a potential network
    depot_groups = (
        merged.groupby(group_col)
        .agg(
            linked_count=("vendor_code", "count"),
            vendor_codes=("vendor_code", list),
            districts=("district", lambda x: list(x.unique())),
            avg_risk=("risk_score", "mean"),
            max_risk=("risk_score", "max"),
        )
        .reset_index()
    )
    depot_groups["network_risk"] = (
        depot_groups["avg_risk"] * 0.7 + np.log1p(depot_groups["linked_count"]) * 5
    ).clip(0, 100).round(1)
    depot_groups = depot_groups[depot_groups["linked_count"] >= 2].sort_values(
        "network_risk", ascending=False
    )
    # Normalise column name so downstream code can always use depot_code
    if group_col != "depot_code":
        depot_groups = depot_groups.rename(columns={group_col: "depot_code"})

    out = PROCESSED_DIR / "repeat_entity_profiles.csv"
    depot_groups.to_csv(out, index=False)
    logger.info("Repeat entity profiles: %d depot networks identified", len(depot_groups))
    return depot_groups


def build_entity_link_table(risk_scores: pd.DataFrame) -> pd.DataFrame:
    """
    Schema-ready entity link table.
    Populated with sales-derived linkage when FIR data is absent.
    """
    records = []
    if "vendor_code" not in risk_scores.columns:
        return pd.DataFrame()

    high_risk_codes = risk_scores[risk_scores["risk_band"].isin(["High", "Critical"])]["vendor_code"].tolist()

    for vc in high_risk_codes[:200]:
        records.append({
            "source_type": "Retailer",
            "source_id": vc,
            "target_type": "District",
            "target_id": risk_scores[risk_scores["vendor_code"] == vc]["district"].values[0]
            if "district" in risk_scores.columns else "Unknown",
            "link_type": "LOCATED_IN",
            "confidence": 1.0,
            "data_source": "retailer_master",
        })

    df = pd.DataFrame(records)
    out = PROCESSED_DIR / "entity_links.csv"
    df.to_csv(out, index=False)
    logger.info("Entity link table: %d links", len(df))
    return df
