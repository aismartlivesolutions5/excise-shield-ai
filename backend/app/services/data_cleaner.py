"""
Data cleaner for ExciseShield AI.
Normalises column names, types, districts, vendor codes, and lat/lng.
"""
import json
import re
import logging
from datetime import date
from pathlib import Path
import pandas as pd
import numpy as np

logger = logging.getLogger(__name__)
REPORT_DIR = Path(__file__).parents[3] / "artifacts" / "reports"
REPORT_DIR.mkdir(parents=True, exist_ok=True)

AP_DISTRICTS = [
    "Anantapuramu", "Bapatla", "Chittoor", "East Godavari", "Eluru",
    "Guntur", "Kakinada", "Konaseema", "Krishna", "Kurnool", "NTR",
    "Nandyal", "Palnadu", "Prakasam", "Srikakulam", "SPR Nellore",
    "Tirupati", "Visakhapatnam", "Vizianagaram", "West Godavari",
    "YSR", "Alluri Sitharama Raju", "Anakapalli", "Parvathipuram Manyam",
    "Sri Sathya Sai", "Sri Balaji",
]


def _repair_dayfirst_excel_dates(series: pd.Series, dataset_name: str) -> pd.Series:
    """
    Department exports use Indian DD-MM-YYYY dates. Some Excel files already store
    ambiguous dates as MM-DD-YYYY datetimes, so dayfirst=True alone cannot recover
    them. For parsed dates where both day and month are <= 12, swap them back.
    """
    parsed = pd.to_datetime(series, errors="coerce", dayfirst=True)
    valid = parsed.notna()
    ambiguous = valid & (parsed.dt.day <= 12) & (parsed.dt.month <= 12)

    repaired = parsed.copy()
    swapped = pd.to_datetime(
        {
            "year": parsed.loc[ambiguous].dt.year,
            "month": parsed.loc[ambiguous].dt.day,
            "day": parsed.loc[ambiguous].dt.month,
        },
        errors="coerce",
    )
    repaired.loc[ambiguous] = swapped

    scoring_date = pd.Timestamp(date.today())
    future_after_repair = repaired.notna() & (repaired > scoring_date)
    report = {
        "dataset": dataset_name,
        "scoring_date": scoring_date.date().isoformat(),
        "rows": int(len(series)),
        "invalid_dates": int(repaired.isna().sum()),
        "ambiguous_dates_repaired": int(ambiguous.sum()),
        "future_dates_after_repair": int(future_after_repair.sum()),
        "min_date": repaired.min().date().isoformat() if repaired.notna().any() else None,
        "max_date": repaired.max().date().isoformat() if repaired.notna().any() else None,
        "rule": "Parsed as day-first and swapped month/day for ambiguous Excel datetimes where day<=12 and month<=12.",
    }
    out = REPORT_DIR / f"{dataset_name}_date_quality.json"
    with open(out, "w") as f:
        json.dump(report, f, indent=2)

    if future_after_repair.any():
        logger.warning(
            "%s has %d future dates after date repair; these rows will be dropped",
            dataset_name,
            int(future_after_repair.sum()),
        )
    logger.info(
        "%s dates repaired: %d ambiguous rows | range %s to %s",
        dataset_name,
        int(ambiguous.sum()),
        report["min_date"],
        report["max_date"],
    )
    return repaired


def _snake(col: str) -> str:
    col = str(col).strip()
    col = re.sub(r"[^a-zA-Z0-9]+", "_", col)
    return col.lower().strip("_")


def clean_retailers(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df.columns = [_snake(c) for c in df.columns]
    df = df.rename(columns={
        "code": "vendor_code",
        "name": "vendor_name",
        "districtname": "district",
        "circlename": "circle",
        "depotcode": "depot_code",
        "vendortype": "vendor_type",
        "latitude": "lat",
        "longitude": "lng",
    })
    # Clean HTML entities from names
    df["vendor_name"] = df["vendor_name"].str.replace("&amp;", "&", regex=False)
    df["vendor_code"] = df["vendor_code"].astype(str).str.strip()
    df["district"] = df["district"].str.strip()
    df["vendor_type"] = df["vendor_type"].str.strip()
    # Validate lat/lng
    df["lat"] = pd.to_numeric(df["lat"], errors="coerce")
    df["lng"] = pd.to_numeric(df["lng"], errors="coerce")
    df.loc[(df["lat"] < 12) | (df["lat"] > 20), "lat"] = np.nan
    df.loc[(df["lng"] < 76) | (df["lng"] > 85), "lng"] = np.nan
    df["has_coords"] = df["lat"].notna() & df["lng"].notna()
    logger.info("Retailers cleaned: %d rows, %d with coords", len(df), df["has_coords"].sum())
    return df


def clean_sales_daily(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df.columns = [_snake(c) for c in df.columns]
    df = df.rename(columns={
        "vendorid": "vendor_id",
        "districtname": "district",
        "totalbottles": "total_bottles",
        "salevalue": "sale_value",
    })
    # Clean vendor_id — extract numeric code prefix
    df["vendor_id"] = df["vendor_id"].astype(str).str.strip()
    df["vendor_code"] = df["vendor_id"].str.extract(r"^(\d+)")[0]
    df["vendor_name"] = df["vendor_id"].str.replace("&amp;", "&", regex=False)

    df["date"] = _repair_dayfirst_excel_dates(df["date"], "sales_daily")
    df["district"] = df["district"].str.strip()
    for col in ["cases", "bottles", "total_bottles", "sale_value"]:
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)

    scoring_date = pd.Timestamp(date.today())
    future_mask = df["date"] > scoring_date
    if future_mask.any():
        logger.warning("Dropping %d future-dated sales_daily rows", int(future_mask.sum()))
        df = df[~future_mask]
    df = df.dropna(subset=["date"])
    df = df.sort_values("date")
    logger.info("Daily sales cleaned: %d rows, date %s to %s",
                len(df), df["date"].min().date(), df["date"].max().date())
    return df


def clean_sales_yearly(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df.columns = [_snake(c) for c in df.columns]
    df = df.rename(columns={
        "retailer_name": "vendor_name",
        "depot_code": "depot_code",
        "total_bottles": "total_bottles",
        "sale_value": "sale_value",
    })
    df["vendor_name"] = df["vendor_name"].astype(str).str.replace("&amp;", "&", regex=False).str.strip()
    df["vendor_code"] = df["vendor_name"].str.extract(r"^(\d+)")[0]
    df["date"] = _repair_dayfirst_excel_dates(df["date"], "sales_yearly")
    for col in ["cases", "bottles", "total_bottles", "sale_value"]:
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)
    scoring_date = pd.Timestamp(date.today())
    future_mask = df["date"] > scoring_date
    if future_mask.any():
        logger.warning("Dropping %d future-dated sales_yearly rows", int(future_mask.sum()))
        df = df[~future_mask]
    df = df.dropna(subset=["date"])
    logger.info("Yearly sales cleaned: %d rows", len(df))
    return df


def clean_brands(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df.columns = [_snake(c) for c in df.columns]
    df = df.rename(columns={
        "product_code": "product_code",
        "brand_name": "brand_name",
        "supplier_code": "supplier_code",
        "final_mrp": "mrp",
        "main_distillery": "distillery",
    })
    for col in ["mrp", "basic_price", "issue_price_rounded"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    logger.info("Brands cleaned: %d rows", len(df))
    return df


def clean_labels(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df.columns = [_snake(c) for c in df.columns]
    df["approval_date"] = pd.to_datetime(df.get("approval_date"), errors="coerce")
    logger.info("Labels cleaned: %d rows", len(df))
    return df


def clean_crime_monthly(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["cases"] = pd.to_numeric(df["cases"], errors="coerce").fillna(0)
    df = df[df["year"].isin(range(2019, 2027))]
    df = df[df["month"].str.upper().isin(
        ["JAN", "FEB", "MAR", "APR", "MAY", "JUN",
         "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]
    )]
    df["period"] = pd.to_datetime(df["period"], errors="coerce")
    future_mask = df["period"] > pd.Timestamp(date.today())
    if future_mask.any():
        logger.warning("Dropping %d future-dated crime monthly rows", int(future_mask.sum()))
        df = df[~future_mask]
    logger.info("Crime monthly cleaned: %d rows", len(df))
    return df
