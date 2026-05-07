"""
FIR text NLP extraction.

If data/raw/fir_texts.csv exists, it should contain fir_id, case_id, fir_text.
When it is absent, this module generates FIR-style narratives from the derived
case intelligence so the extraction workflow remains demonstrable.
"""
import json
import logging
import re
from datetime import date
from pathlib import Path

import pandas as pd

logger = logging.getLogger(__name__)
ROOT = Path(__file__).parents[3]
RAW_DIR = ROOT / "data" / "raw"
PROCESSED_DIR = ROOT / "data" / "processed"
REPORT_DIR = ROOT / "artifacts" / "reports"
DATA_STATUS = "derived_demo_pending_fir_text"

CRIME_PATTERNS = {
    "ID_LIQUOR": re.compile(r"\b(illicit distillation|id liquor|natsara)\b", re.I),
    "NDPL": re.compile(r"\b(ndpl|non[- ]duty[- ]paid|non duty paid)\b", re.I),
    "SPURIOUS": re.compile(r"\b(spurious|fake label|reused bottle)\b", re.I),
    "DPL": re.compile(r"\b(dpl|duty paid liquor|diversion)\b", re.I),
    "GANJA": re.compile(r"\b(ganja|ndps|narcotic)\b", re.I),
}


def _generated_fir_text(row: pd.Series) -> str:
    return (
        f"FIR {row['case_id']} registered at {row['station_name']} on {row['case_date']}. "
        f"Accused person {row.get('offender_name', row['offender_id'])} bearing NIC {row.get('nic_id', '')} "
        f"was linked to {row['crime_type']} activity near {row['district']}. "
        f"Vehicle {row.get('vehicle_reg_no', '')} ({row.get('vehicle_type', '')}) was intercepted at "
        f"{row['checkpost_name']} on route {row.get('route_id', '')} {row['route_name']}. Storage point {row['storage_point_id']} "
        f"was identified as {row['storage_type']}. Modus operandi: {row['modus_operandi']}. "
        f"Seizure quantity was {row['seizure_quantity_litres']} litres and penalty was Rs {row['penalty_amount']}."
    )


def _load_or_generate_fir_texts(case_df: pd.DataFrame) -> pd.DataFrame:
    source = RAW_DIR / "fir_texts.csv"
    if source.exists():
        df = pd.read_csv(source)
        df = df.rename(columns={"text": "fir_text", "fir_no": "fir_id"})
        if "fir_id" not in df.columns:
            df["fir_id"] = [f"FIR-{i + 1:05d}" for i in range(len(df))]
        if "case_id" not in df.columns and "case_id" in case_df.columns:
            df["case_id"] = df["fir_id"].map(dict(zip(case_df["case_id"], case_df["case_id"]))).fillna("")
        df["source_status"] = "official_fir_text"
        return df[["fir_id", "case_id", "fir_text", "source_status"]]

    rows = []
    for _, row in case_df.head(250).iterrows():
        rows.append({
            "fir_id": f"FIR-{row['case_id']}",
            "case_id": row["case_id"],
            "fir_text": _generated_fir_text(row),
            "source_status": DATA_STATUS,
        })
    return pd.DataFrame(rows)


def _extract_entities(text: str) -> list[dict]:
    entities = []
    for crime_type, pattern in CRIME_PATTERNS.items():
        if pattern.search(text):
            entities.append({"entity_type": "CrimeType", "entity_value": crime_type, "confidence": 0.88})

    for match in re.finditer(r"\bAP\d{2}[A-Z]{2}\d{4}\b", text):
        entities.append({"entity_type": "Vehicle", "entity_value": match.group(0), "confidence": 0.95})

    for match in re.finditer(r"\bNIC-[A-Z0-9]{3}-\d{5}\b", text):
        entities.append({"entity_type": "NIC", "entity_value": match.group(0), "confidence": 0.94})

    for match in re.finditer(r"\bCASE-\d{4}-\d{4}-\d\b", text):
        entities.append({"entity_type": "Case", "entity_value": match.group(0), "confidence": 0.99})

    for match in re.finditer(r"\bSP-[A-Z0-9-]+-\d{2}\b", text):
        entities.append({"entity_type": "StoragePoint", "entity_value": match.group(0), "confidence": 0.9})

    for match in re.finditer(r"\b(R-[A-Z]+-\d{2}|R-INT-\d{2})\b", text):
        entities.append({"entity_type": "Route", "entity_value": match.group(0), "confidence": 0.86})

    person_match = re.search(r"Accused person ([A-Za-z ]+) bearing NIC", text)
    if person_match:
        entities.append({"entity_type": "Person", "entity_value": person_match.group(1).strip(), "confidence": 0.84})

    checkpost_match = re.search(r"intercepted at ([A-Za-z /-]+(?:Check Point|Verification Point))", text)
    if checkpost_match:
        entities.append({"entity_type": "CheckPost", "entity_value": checkpost_match.group(1).strip(), "confidence": 0.83})

    return entities


def build_fir_nlp_outputs(case_intelligence: pd.DataFrame) -> dict[str, pd.DataFrame]:
    if case_intelligence is None or case_intelligence.empty:
        return {}

    fir_texts = _load_or_generate_fir_texts(case_intelligence)
    case_lookup = case_intelligence.set_index("case_id").to_dict(orient="index")

    entity_rows = []
    linkage_rows = []
    for _, row in fir_texts.iterrows():
        fir_id = row["fir_id"]
        case_id = row.get("case_id", "")
        entities = _extract_entities(str(row["fir_text"]))
        case_meta = case_lookup.get(case_id, {})

        for ent in entities:
            entity_rows.append({
                "fir_id": fir_id,
                "case_id": case_id,
                "entity_type": ent["entity_type"],
                "entity_value": ent["entity_value"],
                "confidence": ent["confidence"],
                "source_status": row["source_status"],
            })

            if case_id:
                linkage_rows.append({
                    "source_type": "FIR",
                    "source_id": fir_id,
                    "target_type": ent["entity_type"],
                    "target_id": ent["entity_value"],
                    "case_id": case_id,
                    "link_type": "MENTIONS",
                    "confidence": ent["confidence"],
                    "source_status": row["source_status"],
                })

        if case_meta:
            linkage_rows.extend([
                {
                    "source_type": "FIR",
                    "source_id": fir_id,
                    "target_type": "Offender",
                    "target_id": case_meta.get("offender_id"),
                    "case_id": case_id,
                    "link_type": "LINKED_OFFENDER",
                    "confidence": 0.82,
                    "source_status": row["source_status"],
                },
                {
                    "source_type": "FIR",
                    "source_id": fir_id,
                    "target_type": "Kingpin",
                    "target_id": case_meta.get("kingpin_id"),
                    "case_id": case_id,
                    "link_type": "LINKED_KINGPIN",
                    "confidence": 0.7,
                    "source_status": row["source_status"],
                },
            ])

    entities = pd.DataFrame(entity_rows)
    links = pd.DataFrame(linkage_rows)

    outputs = {
        "fir_text_records": fir_texts,
        "fir_nlp_entities": entities,
        "fir_nlp_linkages": links,
    }
    for name, df in outputs.items():
        df.to_csv(PROCESSED_DIR / f"{name}.csv", index=False)

    report = {
        "generated_date": date.today().isoformat(),
        "source_status": fir_texts["source_status"].iloc[0] if not fir_texts.empty else DATA_STATUS,
        "fir_records": int(len(fir_texts)),
        "entities_extracted": int(len(entities)),
        "linkages_extracted": int(len(links)),
        "entity_types": sorted(entities["entity_type"].unique().tolist()) if not entities.empty else [],
        "note": "Use data/raw/fir_texts.csv with fir_id, case_id, fir_text to run on official FIR text.",
    }
    with open(REPORT_DIR / "fir_nlp_report.json", "w") as f:
        json.dump(report, f, indent=2)

    logger.info("FIR NLP built: %d FIRs | %d entities | %d links", len(fir_texts), len(entities), len(links))
    return outputs
