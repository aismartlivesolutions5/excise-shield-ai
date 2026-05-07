"""
Data loader for ExciseShield AI.
Reads all department Excel files and returns clean DataFrames.
"""
import logging
from pathlib import Path
import pandas as pd

logger = logging.getLogger(__name__)

RAW_DIR = Path(__file__).parents[3] / "data" / "raw"

FILE_MAP = {
    "crime": "MONTH WISE DATA ID NDPL DPL GANJA FROM 2019 TO 09-02-2026.xlsx",
    "retailers": "Retailer Info.xlsx",
    "sales_daily": "Retailer Wise Sales(in).xlsx",
    "sales_yearly": "Retailer Sales Year wise -1.xlsx",
    "brands": "Brand & Supplier Info.xlsx",
    "labels": "Label Approvals_2025_2026.xlsx",
    "pharma": "Statement Pharma Molasses and Distillery March 26.xlsx",
}

CRIME_SHEET_MAP = {
    "Table 1": "ID_LIQUOR",
    "Table 2": "NDPL",
    "Table 3": "SPURIOUS",
    "Table 4": "DPL",
    "Table 5": "GANJA",
}

MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN",
          "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]
YEARS = [2019, 2020, 2021, 2022, 2023, 2024, 2025, 2026]


def _resolve(key: str) -> Path:
    path = RAW_DIR / FILE_MAP[key]
    if not path.exists():
        raise FileNotFoundError(f"Missing file: {path}")
    return path


def load_retailers() -> pd.DataFrame:
    df = pd.read_excel(_resolve("retailers"), sheet_name="Active Vendors")
    logger.info("Retailers loaded: %d rows, %d cols", *df.shape)
    return df


def load_sales_daily() -> pd.DataFrame:
    df = pd.read_excel(_resolve("sales_daily"))
    logger.info("Daily sales loaded: %d rows", len(df))
    return df


def load_sales_yearly() -> pd.DataFrame:
    df = pd.read_excel(_resolve("sales_yearly"))
    logger.info("Yearly sales loaded: %d rows", len(df))
    return df


def load_brands() -> pd.DataFrame:
    df = pd.read_excel(_resolve("brands"))
    logger.info("Brands loaded: %d rows", len(df))
    return df


def load_labels() -> pd.DataFrame:
    df = pd.read_excel(_resolve("labels"))
    logger.info("Labels loaded: %d rows", len(df))
    return df


def _parse_crime_sheet(xl: pd.ExcelFile, sheet: str, crime_type: str) -> pd.DataFrame:
    """
    Parse a multi-header crime sheet into a long-format DataFrame.
    Auto-detects which column contains month names (different sheets use different layouts).
    """
    raw = xl.parse(sheet, header=None)
    MONTHS_SET = set(MONTHS)

    # Find the column that contains month names
    month_col = None
    for col_idx in range(min(10, raw.shape[1])):
        col_vals = raw.iloc[:, col_idx].astype(str).str.upper().str.strip()
        if col_vals.isin(MONTHS_SET).sum() >= 6:
            month_col = col_idx
            break

    if month_col is None:
        logger.warning("No month column found in sheet %s", sheet)
        return pd.DataFrame()

    month_rows = raw[raw.iloc[:, month_col].astype(str).str.upper().str.strip().isin(MONTHS_SET)].copy()

    if month_rows.empty:
        logger.warning("No month rows found in sheet %s", sheet)
        return pd.DataFrame()

    records = []
    for _, row in month_rows.iterrows():
        month = str(row.iloc[month_col]).strip().upper()
        # Only extract numeric values from columns AFTER the month column
        # (avoids picking up serial numbers that appear before the month)
        nums = []
        for col_i, v in enumerate(row.values):
            if col_i <= month_col:
                continue
            try:
                if v is not None and str(v) not in ("nan", ""):
                    fv = float(v)
                    if not (fv != fv):  # skip NaN
                        nums.append(fv)
            except (ValueError, TypeError):
                pass

        # First 8 numeric values after month column = cases per year 2019-2026
        for yi, year in enumerate(YEARS):
            if yi < len(nums):
                records.append({
                    "crime_type": crime_type,
                    "month": month,
                    "year": year,
                    "cases": nums[yi],
                })

    df = pd.DataFrame(records)
    if df.empty:
        return df
    # Deduplicate: keep first occurrence of each (crime_type, month, year)
    df = df.drop_duplicates(subset=["crime_type", "month", "year"], keep="first")
    # Add a proper date column for the first day of that month/year
    month_num = {m: i + 1 for i, m in enumerate(MONTHS)}
    df["month_num"] = df["month"].map(month_num)
    df["period"] = pd.to_datetime(
        df["year"].astype(str) + "-" + df["month_num"].astype(str).str.zfill(2) + "-01",
        errors="coerce",
    )
    return df


def load_crime_monthly() -> pd.DataFrame:
    """
    Load all 5 crime sheets and return a unified long-format DataFrame.
    Columns: crime_type, month, year, cases, period
    """
    xl = pd.ExcelFile(_resolve("crime"))
    frames = []
    for sheet, crime_type in CRIME_SHEET_MAP.items():
        df = _parse_crime_sheet(xl, sheet, crime_type)
        if not df.empty:
            frames.append(df)
    result = pd.concat(frames, ignore_index=True)
    logger.info("Crime monthly loaded: %d rows, %d crime types", len(result), result["crime_type"].nunique())
    return result


def load_all() -> dict:
    """Load and return all datasets as a dict keyed by name."""
    return {
        "retailers": load_retailers(),
        "sales_daily": load_sales_daily(),
        "sales_yearly": load_sales_yearly(),
        "brands": load_brands(),
        "labels": load_labels(),
        "crime_monthly": load_crime_monthly(),
    }
