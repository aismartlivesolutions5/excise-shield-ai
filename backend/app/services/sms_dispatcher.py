"""
SMS / WhatsApp Alert Dispatcher
Uses MSG91 (Indian SMS gateway) for AP Excise context.
Set env vars: MSG91_AUTH_KEY, MSG91_SENDER_ID, MSG91_TEMPLATE_ID
Falls back to logging when not configured.
"""
import json
import logging
import os
from datetime import datetime
from pathlib import Path

logger = logging.getLogger(__name__)
LOG_DIR = Path(__file__).parents[3] / "data" / "demo"

DISTRICT_PHONES = {
    "Visakhapatnam": "+919400000001", "Vizianagaram": "+919400000002",
    "Srikakulam": "+919400000003", "East Godavari": "+919400000004",
    "West Godavari": "+919400000005", "Krishna": "+919400000006",
    "Guntur": "+919400000007", "Prakasam": "+919400000008",
    "Sri Potti Sri Ramulu Nellore": "+919400000009", "Chittoor": "+919400000010",
    "YSR": "+919400000011", "Kurnool": "+919400000012",
    "Anantapuramu": "+919400000013", "Tirupati": "+919400000014",
    "NTR": "+919400000015",
}


def _msg91_send(mobile: str, message: str) -> dict:
    auth_key = os.getenv("MSG91_AUTH_KEY", "")
    sender_id = os.getenv("MSG91_SENDER_ID", "EXCISE")
    if not auth_key:
        return {"status": "simulated", "mobile": mobile, "message": message}

    try:
        import requests
        payload = {
            "sender": sender_id,
            "route": "4",
            "country": "91",
            "sms": [{"message": message, "to": [mobile.replace("+91", "")]}],
        }
        resp = requests.post(
            "https://api.msg91.com/api/sendhttp.php",
            json=payload,
            headers={"authkey": auth_key, "Content-Type": "application/json"},
            timeout=5,
        )
        return {"status": "sent", "mobile": mobile, "response": resp.text}
    except Exception as e:
        logger.warning("MSG91 send failed: %s", e)
        return {"status": "failed", "error": str(e)}


def dispatch_critical_alerts(alerts: list) -> list:
    """
    Send SMS to district officers for all Critical alerts.
    Returns list of dispatch records.
    """
    dispatched = []
    sent_districts = set()  # one SMS per district per run

    for alert in alerts:
        if alert.get("risk_band") != "Critical":
            continue
        district = alert.get("district", "Unknown")
        if district in sent_districts:
            continue

        mobile = DISTRICT_PHONES.get(district, os.getenv("DEMO_OFFICER_PHONE", ""))
        if not mobile:
            continue

        risk = alert.get("risk_score", 0)
        vendor = alert.get("vendor_name", alert.get("entity_id", "Unknown"))
        activity = alert.get("probable_activity", "suspicious activity")
        action = alert.get("recommended_action", "Inspect immediately")

        message = (
            f"[ExciseShield AI] CRITICAL ALERT - {district}\n"
            f"Outlet: {vendor} | Risk: {risk:.0f}/100\n"
            f"Activity: {activity}\n"
            f"Action: {action}\n"
            f"Time: {datetime.now().strftime('%d-%b %H:%M')}"
        )

        result = _msg91_send(mobile, message)
        result.update({
            "district": district,
            "vendor_name": vendor,
            "alert_id": alert.get("alert_id", ""),
            "dispatched_at": datetime.now().isoformat(),
        })
        dispatched.append(result)
        sent_districts.add(district)

        logger.info("SMS dispatched → %s (%s): %s", district, mobile, result["status"])

    # Log dispatch record
    log_path = LOG_DIR / "sms_dispatch_log.json"
    existing = []
    if log_path.exists():
        try:
            with open(log_path) as f:
                existing = json.load(f)
        except Exception:
            existing = []
    existing.extend(dispatched)
    with open(log_path, "w") as f:
        json.dump(existing[-500:], f, indent=2, default=str)  # keep last 500

    logger.info("Dispatched %d SMS alerts", len(dispatched))
    return dispatched


def get_dispatch_log() -> list:
    log_path = LOG_DIR / "sms_dispatch_log.json"
    if not log_path.exists():
        return []
    try:
        with open(log_path) as f:
            return json.load(f)
    except Exception:
        return []
