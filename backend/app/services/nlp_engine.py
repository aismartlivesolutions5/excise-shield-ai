"""
NLP Intelligence Engine for FIR text analysis.
- Entity extraction: vehicle numbers, quantities, legal sections
- Offense severity scoring from narrative text
- Keyword-based offense detection
- Optional spaCy NER (graceful fallback to regex)
"""
import re
import logging
import numpy as np
import pandas as pd
from pathlib import Path
from collections import Counter

logger = logging.getLogger(__name__)
PROCESSED_DIR = Path(__file__).parents[3] / "data" / "processed"

VEHICLE_RE = re.compile(r'\b(?:AP|TS)\s*\d{2}\s*[A-Z]{1,2}\s*\d{3,4}\b', re.IGNORECASE)
AMOUNT_RE = re.compile(r'(\d+(?:\.\d+)?)\s*(liters?|litres?|kg|kilograms?|bottles?|cases?)', re.IGNORECASE)
VALUE_RE = re.compile(r'Rs\.?\s*([\d,]+)', re.IGNORECASE)
SECTION_RE = re.compile(r'Sec(?:tion)?\s*[\d]+(?:\([^\)]*\))?\s*(?:AP Excise Act|NDPS Act|IPC)', re.IGNORECASE)

OFFENSE_KEYWORDS = {
    "NDPL": ["ndpl", "non duty", "non-duty", "arrack", "illicit brew", "country liquor"],
    "SPURIOUS": ["spurious", "hooch", "industrial spirit", "methanol", "poisonous", "adulterated"],
    "GANJA": ["ganja", "cannabis", "marijuana", "hemp", "weed", "bhang"],
    "ID_LIQUOR": ["imfl", "foreign liquor", "id liquor", "without license", "unlicensed", "imfl"],
    "DPL": ["duty paid", "dpl", "excess stock", "beyond hours", "over limit"],
}

SEVERITY_PATTERNS = {
    r'death|fatal|died|casualt': 1.0,
    r'hospitaliz|injur|hospital': 0.85,
    r'gang|organized|network|syndicate': 0.9,
    r'kingpin|mastermind|head|ringleader': 0.95,
    r'interstate|inter-state|border': 0.75,
    r'large quantity|massive|huge|bulk|substantial': 0.75,
    r'minor|child|school|juvenile': 0.8,
    r'repeat|habitual|previous record|prior offense': 0.7,
}


def _extract_entities(text: str) -> dict:
    if not isinstance(text, str) or not text.strip():
        return {"vehicles": [], "quantities": [], "values": [], "sections": [], "offenses": []}

    vehicles = list(set(VEHICLE_RE.findall(text)))
    quantities = [f"{m.group(1)} {m.group(2)}" for m in AMOUNT_RE.finditer(text)]
    values = [m.group(1).replace(",", "") for m in VALUE_RE.finditer(text)]
    sections = [m.group() for m in SECTION_RE.finditer(text)]

    tl = text.lower()
    offenses = [o for o, kws in OFFENSE_KEYWORDS.items() if any(k in tl for k in kws)]

    return {
        "vehicles": vehicles[:3],
        "quantities": quantities[:3],
        "values": values[:2],
        "sections": sections[:2],
        "offenses": offenses,
    }


def _severity_score(text: str) -> float:
    if not isinstance(text, str):
        return 0.3
    tl = text.lower()
    score = 0.3
    for pattern, weight in SEVERITY_PATTERNS.items():
        if re.search(pattern, tl):
            score = max(score, weight)
    return round(score, 3)


def _try_spacy_ner(texts: list) -> list:
    try:
        import spacy
        nlp = spacy.load("en_core_web_sm")
        results = []
        for text in texts:
            if not isinstance(text, str):
                results.append({})
                continue
            doc = nlp(text[:500])
            results.append({
                "spacy_persons": [e.text for e in doc.ents if e.label_ == "PERSON"][:3],
                "spacy_orgs": [e.text for e in doc.ents if e.label_ == "ORG"][:2],
                "spacy_money": [e.text for e in doc.ents if e.label_ == "MONEY"][:2],
            })
        return results
    except Exception:
        return [{}] * len(texts)


def analyze_fir_corpus(fir_df: pd.DataFrame) -> tuple:
    df = fir_df.copy()

    # Severity scores
    df["nlp_severity_score"] = df["case_description"].apply(_severity_score)
    df["is_high_severity_nlp"] = df["nlp_severity_score"] >= 0.7

    # Entity extraction
    entities = df["case_description"].apply(_extract_entities)
    df["nlp_vehicles"] = entities.apply(lambda x: str(x.get("vehicles", [])))
    df["nlp_quantities"] = entities.apply(lambda x: str(x.get("quantities", [])))
    df["nlp_sections"] = entities.apply(lambda x: str(x.get("sections", [])))
    df["nlp_detected_offenses"] = entities.apply(lambda x: str(x.get("offenses", [])))

    # Optional spaCy enrichment
    spacy_results = _try_spacy_ner(df["case_description"].tolist())
    df["spacy_persons"] = [r.get("spacy_persons", []) for r in spacy_results]
    df["spacy_money"] = [r.get("spacy_money", []) for r in spacy_results]

    # Corpus-level stats
    all_offenses = []
    for ents in entities:
        all_offenses.extend(ents.get("offenses", []))
    offense_freq = dict(Counter(all_offenses))

    # Most common legal sections
    all_sections = []
    for ents in entities:
        all_sections.extend(ents.get("sections", []))
    section_freq = dict(Counter(all_sections).most_common(10))

    # Save enriched analysis
    save_cols = [
        "fir_id", "date", "district", "person_id", "person_name", "offense_type",
        "seized_qty", "seized_value_inr", "nlp_severity_score", "is_high_severity_nlp",
        "nlp_vehicles", "nlp_quantities", "nlp_sections", "nlp_detected_offenses",
    ]
    available = [c for c in save_cols if c in df.columns]
    df[available].to_csv(PROCESSED_DIR / "fir_nlp_analysis.csv", index=False)

    logger.info("NLP analysis: %d FIRs | %d high-severity | offense freq: %s",
                len(df), df["is_high_severity_nlp"].sum(), offense_freq)

    corpus_stats = {
        "total_firs_analyzed": len(df),
        "high_severity_count": int(df["is_high_severity_nlp"].sum()),
        "offense_frequency": offense_freq,
        "top_sections": section_freq,
        "avg_severity_score": round(float(df["nlp_severity_score"].mean()), 3),
    }
    return df, corpus_stats
