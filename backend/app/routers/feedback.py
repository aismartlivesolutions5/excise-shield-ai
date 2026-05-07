import json
import logging
from datetime import datetime
from pathlib import Path
from fastapi import APIRouter
from backend.app.models.schemas import FeedbackIn
from backend.app.db import persistent
from backend.app.db.supabase_client import service_client

router = APIRouter(prefix="/api/v1", tags=["feedback"])
logger = logging.getLogger(__name__)

FEEDBACK_LOG = Path(__file__).parents[3] / "data" / "demo" / "officer_feedback.jsonl"


@router.post("/officer-feedback")
def officer_feedback(payload: FeedbackIn):
    record = payload.model_dump()
    record["timestamp"] = datetime.utcnow().isoformat()
    with open(FEEDBACK_LOG, "a") as f:
        f.write(json.dumps(record) + "\n")
    persistent.save_feedback(record)
    client = service_client()
    if client is not None:
        try:
            client.insert("raid_feedback", [{
                "timestamp": record["timestamp"],
                "alert_id": record.get("alert_id"),
                "officer_id": record.get("officer_id"),
                "action_taken": record.get("action_taken"),
                "outcome": record.get("outcome"),
                "notes": record.get("notes"),
                "payload": record,
            }])
        except Exception as exc:
            logger.warning("Supabase feedback insert failed: %s", exc)
    logger.info("Feedback saved: alert=%s outcome=%s", payload.alert_id, payload.outcome)
    return {"status": "saved", "alert_id": payload.alert_id}


@router.get("/pilot/feedback-learning")
def pilot_feedback_learning():
    """Return pilot outcome learning and threshold-calibration guidance."""
    return persistent.feedback_learning_summary()


@router.get("/audit-log")
def audit_log(limit: int = 200):
    """Return persistent audit trail rows."""
    return persistent.fetch_audit(limit=limit)


@router.get("/repeat-offenders")
def repeat_offenders(limit: int = 20):
    """Return repeat entity / network profiles."""
    from backend.app.db import database
    df = database.get_offender_profiles()
    if df is None:
        return []
    return df.sort_values(
        "repeat_score" if "repeat_score" in df.columns else "network_risk",
        ascending=False,
    ).head(limit).fillna("").to_dict(orient="records")


@router.get("/kingpins")
def kingpins(limit: int = 20):
    """Return high-centrality kingpin profiles."""
    from backend.app.db import database
    df = database.get_kingpin_profiles()
    if df is None:
        return []
    return df.sort_values("centrality_score", ascending=False).head(limit).fillna("").to_dict(orient="records")


@router.get("/entity-links")
def entity_links(limit: int = 500):
    """Return graph edges for case/offender/route/linkage visualization."""
    from backend.app.db import database
    df = database.get_entity_links()
    if df is None:
        return []
    return df.head(limit).fillna("").to_dict(orient="records")


@router.get("/graph-centrality")
def graph_centrality(limit: int = 100):
    """Return graph centrality scores for kingpin/linkage analysis."""
    from backend.app.db import database
    df = database.get_graph_centrality()
    if df is None:
        return []
    return df.sort_values("network_priority_score", ascending=False).head(limit).fillna("").to_dict(orient="records")


@router.get("/fir-nlp/entities")
def fir_nlp_entities(limit: int = 200):
    """Return extracted entities from FIR text."""
    from backend.app.db import database
    df = database.get_fir_nlp_entities()
    if df is None:
        return []
    return df.head(limit).fillna("").to_dict(orient="records")


@router.get("/fir-nlp/linkages")
def fir_nlp_linkages(limit: int = 200):
    """Return FIR-to-entity linkage edges."""
    from backend.app.db import database
    df = database.get_fir_nlp_linkages()
    if df is None:
        return []
    return df.head(limit).fillna("").to_dict(orient="records")
