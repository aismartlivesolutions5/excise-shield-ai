from datetime import datetime
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from backend.app.db import persistent

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


class LoginIn(BaseModel):
    officer_id: str
    role: str
    station: str = "State HQ"
    station_id: str | None = None
    district: str | None = None


DEMO_ROLES = {
    "station_officer": "Station Officer",
    "district_supervisor": "District Supervisor",
    "state_analyst": "State Analyst",
    "admin": "System Admin",
}


@router.post("/login")
def login(payload: LoginIn):
    role = payload.role.lower()
    if role not in DEMO_ROLES:
        raise HTTPException(400, "Unsupported role")
    token = f"demo-{role}-{uuid4().hex[:12]}"
    result = {
        "token": token,
        "officer_id": payload.officer_id,
        "role": role,
        "role_label": DEMO_ROLES[role],
        "station": payload.station,
        "station_id": payload.station_id,
        "district": payload.district,
        "login_time": datetime.utcnow().isoformat(),
        "permissions": _permissions(role),
        "source_status": "demo_login_supabase_auth_mapping_ready",
        "production_auth_note": "Map auth.users.id to officer_auth_users.officer_id in Supabase for station/district RLS enforcement.",
    }
    persistent.write_audit(
        actor=payload.officer_id,
        action="login",
        entity_type="role",
        entity_id=role,
        details={"station": payload.station, "station_id": payload.station_id, "district": payload.district},
    )
    return result


@router.get("/roles")
def roles():
    return [{"role": role, "label": label, "permissions": _permissions(role)} for role, label in DEMO_ROLES.items()]


def _permissions(role: str) -> list[str]:
    base = ["view_dashboard", "view_alerts"]
    if role == "station_officer":
        return base + ["submit_feedback", "view_station_plan"]
    if role == "district_supervisor":
        return base + ["submit_feedback", "view_station_plan", "view_district_routes", "review_audit"]
    if role == "state_analyst":
        return base + ["view_networks", "view_products", "view_validation", "review_audit"]
    return base + ["admin", "review_audit", "view_networks", "view_products", "submit_feedback"]
