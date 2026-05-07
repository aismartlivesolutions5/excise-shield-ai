from typing import Any, Optional
from pydantic import BaseModel


class AlertOut(BaseModel):
    alert_id: str
    alert_type: str
    entity_type: str
    entity_id: str
    vendor_name: Optional[str] = None
    district: Optional[str] = None
    vendor_type: Optional[str] = None
    risk_score: float
    risk_band: str
    probable_activity: str
    recommended_action: str
    reason_codes: list[str]
    human_reasons: list[str]
    linked_case_id: Optional[str] = None
    linked_offender_id: Optional[str] = None
    linked_family_id: Optional[str] = None
    linked_kingpin_id: Optional[str] = None
    route_id: Optional[str] = None
    route_name: Optional[str] = None
    checkpost_name: Optional[str] = None
    storage_point_id: Optional[str] = None
    time_band: Optional[str] = None
    modus_operandi: Optional[str] = None
    source_status: Optional[str] = None
    lat: Optional[float] = None
    lng: Optional[float] = None
    confidence: float
    generated_date: str
    status: str


class OutletRiskOut(BaseModel):
    vendor_code: str
    vendor_name: Optional[str] = None
    district: Optional[str] = None
    vendor_type: Optional[str] = None
    risk_score: float
    risk_band: str
    recommended_action: str
    reason_codes: list[str]
    anomaly_score: float
    spike_ratio: float


class DistrictRiskOut(BaseModel):
    district: str
    risk_score: float
    risk_band: str
    anomaly_count: int
    total_vendors: int
    anomaly_density: float
    recommended_action: str


class HotspotOut(BaseModel):
    crime_type: str
    hotspot_score: float
    trend_direction: str
    confidence: float
    avg_recent_cases: float


class FeedbackIn(BaseModel):
    alert_id: str
    officer_id: str
    action_taken: str
    outcome: str
    notes: Optional[str] = None


class OverviewKPI(BaseModel):
    total_retailers: int
    anomalous_outlets: int
    critical_alerts: int
    high_risk_districts: int
    top_crime_type: str
    top_crime_trend: str
    generated_date: str
