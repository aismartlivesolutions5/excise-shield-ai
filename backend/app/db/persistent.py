import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

DB_PATH = Path(__file__).parents[3] / "data" / "demo" / "exciseshield.sqlite"


def _connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS officer_feedback (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT NOT NULL,
            alert_id TEXT NOT NULL,
            officer_id TEXT NOT NULL,
            action_taken TEXT,
            outcome TEXT,
            notes TEXT
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS audit_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT NOT NULL,
            actor TEXT NOT NULL,
            action TEXT NOT NULL,
            entity_type TEXT,
            entity_id TEXT,
            details_json TEXT
        )
        """
    )
    return conn


def save_feedback(record: dict[str, Any]) -> None:
    timestamp = record.get("timestamp") or datetime.utcnow().isoformat()
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO officer_feedback(timestamp, alert_id, officer_id, action_taken, outcome, notes)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                timestamp,
                record.get("alert_id", ""),
                record.get("officer_id", ""),
                record.get("action_taken", ""),
                record.get("outcome", ""),
                record.get("notes", ""),
            ),
        )
        conn.execute(
            """
            INSERT INTO audit_log(timestamp, actor, action, entity_type, entity_id, details_json)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                timestamp,
                record.get("officer_id", "unknown"),
                "officer_feedback",
                "alert",
                record.get("alert_id", ""),
                json.dumps(record),
            ),
        )


def write_audit(actor: str, action: str, entity_type: str = "", entity_id: str = "", details: dict | None = None) -> None:
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO audit_log(timestamp, actor, action, entity_type, entity_id, details_json)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (datetime.utcnow().isoformat(), actor, action, entity_type, entity_id, json.dumps(details or {})),
        )


def fetch_feedback(limit: int = 500) -> list[dict]:
    with _connect() as conn:
        rows = conn.execute(
            "SELECT * FROM officer_feedback ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [dict(row) for row in rows]


def fetch_audit(limit: int = 200) -> list[dict]:
    with _connect() as conn:
        rows = conn.execute(
            "SELECT * FROM audit_log ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [dict(row) for row in rows]


def feedback_learning_summary() -> dict:
    rows = fetch_feedback(limit=5000)
    total = len(rows)
    if total == 0:
        return {
            "feedback_count": 0,
            "seizure_rate": 0,
            "false_positive_rate": 0,
            "recommendation": "Collect pilot raid outcomes to calibrate thresholds.",
            "source_status": "awaiting_officer_feedback",
        }

    seizure = sum(1 for row in rows if str(row.get("outcome", "")).lower() == "seizure found")
    false_positive = sum(1 for row in rows if str(row.get("outcome", "")).lower() in {"false positive", "clean inspection"})
    seizure_rate = seizure / total
    false_positive_rate = false_positive / total
    if seizure_rate >= 0.5:
        recommendation = "Keep current critical threshold and expand top-K route watchlist."
    elif false_positive_rate >= 0.5:
        recommendation = "Raise critical threshold or require one more evidence factor before raid priority."
    else:
        recommendation = "Continue collecting outcomes; current evidence is not yet decisive."
    return {
        "feedback_count": total,
        "seizure_found": seizure,
        "false_positive_or_clean": false_positive,
        "seizure_rate": round(seizure_rate, 3),
        "false_positive_rate": round(false_positive_rate, 3),
        "recommendation": recommendation,
        "source_status": "pilot_feedback_learning",
    }
