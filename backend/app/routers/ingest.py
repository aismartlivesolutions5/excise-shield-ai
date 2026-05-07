from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from fastapi import APIRouter
from pydantic import BaseModel, Field

from backend.app.db import database, persistent

router = APIRouter(prefix="/api/v1/ingest", tags=["ingest"])

ROOT = Path(__file__).parents[3]
DEMO_DIR = ROOT / "data" / "demo"
LIVE_EVENTS_PATH = DEMO_DIR / "live_enforcement_events.jsonl"


class EnforcementEventIn(BaseModel):
    event_id: str | None = None
    event_type: str = Field(default="fir_or_inspection_update")
    event_time: str | None = None
    case_id: str | None = None
    crime_type: str | None = None
    district: str | None = None
    station_id: str | None = None
    station_name: str | None = None
    vendor_code: str | None = None
    offender_id: str | None = None
    vehicle_reg_no: str | None = None
    route_id: str | None = None
    checkpost_name: str | None = None
    storage_point_id: str | None = None
    lat: float | None = None
    lng: float | None = None
    source_system: str = "official_feed"
    payload: dict[str, Any] = Field(default_factory=dict)


def _read_events(limit: int = 100) -> list[dict]:
    if not LIVE_EVENTS_PATH.exists():
        return []
    rows = []
    for line in LIVE_EVENTS_PATH.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return list(reversed(rows))[:limit]


@router.post("/enforcement-event")
def ingest_enforcement_event(event: EnforcementEventIn):
    """
    Realtime-ready official feed contract.

    In production this endpoint should be called by FIR, inspection, seizure,
    check-post, and mobile field systems. The PoC stores accepted events for
    audit and command-center polling; model recalibration is handled by the
    scoring pipeline and pilot feedback learning loop.
    """
    DEMO_DIR.mkdir(parents=True, exist_ok=True)
    row = event.model_dump()
    row["event_id"] = row.get("event_id") or f"LIVE-{uuid4().hex[:16]}"
    row["received_at"] = datetime.utcnow().isoformat()
    row["event_time"] = row.get("event_time") or row["received_at"]
    row["source_status"] = "official_live_event_ingested_pending_score_refresh"
    with open(LIVE_EVENTS_PATH, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=True) + "\n")
    persistent.write_audit(
        actor=row.get("source_system") or "official_feed",
        action="ingest_enforcement_event",
        entity_type="live_event",
        entity_id=row["event_id"],
        details=row,
    )
    database.invalidate_cache()
    return {
        "accepted": True,
        "event_id": row["event_id"],
        "source_status": row["source_status"],
        "next_step": "Run score_daily.py or scheduled recalibration to fold this event into refreshed risk scores.",
    }


@router.get("/live-events")
def live_events(limit: int = 100):
    return {
        "events": _read_events(limit=limit),
        "source_status": "official_live_event_buffer",
    }
