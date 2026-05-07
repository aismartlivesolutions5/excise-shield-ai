from __future__ import annotations

import re
from datetime import datetime
from uuid import uuid4

from fastapi import APIRouter
from pydantic import BaseModel

from backend.app.db import database, persistent
from backend.app.db.supabase_client import service_client
from backend.app.routers.dashboard import daily_briefing
from backend.app.services.explanation_engine import explain_outlet, explain_offender, explain_route

router = APIRouter(prefix="/api/v1/chat", tags=["chat"])


class ChatIn(BaseModel):
    message: str
    officer_id: str = "dashboard-officer"
    session_id: str | None = None


def _top(df, score_col: str, limit: int = 5):
    if df is None or df.empty:
        return []
    return df.sort_values(score_col, ascending=False).head(limit).fillna("").to_dict(orient="records")


def _district_from_message(message: str) -> str | None:
    lower = message.lower()
    frames = [
        database.get_district_risk(),
        database.get_risk_scores(),
        database.get_case_intelligence(),
    ]
    districts = set()
    for df in frames:
        if df is not None and "district" in df.columns:
            districts.update(str(item) for item in df["district"].dropna().unique())
    for district in sorted(districts, key=len, reverse=True):
        if district.lower() in lower:
            return district
    return None


def _vendor_from_message(message: str) -> str | None:
    match = re.search(r"\b\d{6,12}\b", message)
    return match.group(0) if match else None


def _route_from_message(message: str) -> str | None:
    match = re.search(r"\bR-[A-Z]+-\d+\b", message.upper())
    return match.group(0) if match else None


def _answer_daily() -> dict:
    brief = daily_briefing()
    locations = brief.get("top_locations", [])
    shops = brief.get("urgent_shops", [])
    lines = ["Today's enforcement briefing is ready."]
    if locations:
        top = locations[0]
        lines.append(f"Highest-risk location: {top['location']} in {top['district']} for {top['probable_activity']} risk.")
    if shops:
        shop = shops[0]
        lines.append(f"Top urgent shop: {shop['vendor_code']} ({shop['vendor_name']}) with score {shop['risk_score']}.")
    lines.append("Confirmed prediction accuracy still needs labelled pilot raid/FIR outcomes.")
    return {
        "answer": " ".join(lines),
        "cards": [
            {"title": "Top 10 High-Risk Locations", "type": "locations", "rows": locations[:10]},
            {"title": "Top 5 Urgent Shops", "type": "shops", "rows": shops[:5]},
            {"title": "Route Warnings", "type": "routes", "rows": brief.get("route_warnings", [])[:5]},
        ],
        "sources": ["daily_alerts", "station_watchlist", "risk_scores", "route_watchlist"],
    }


def _answer_shops(message: str) -> dict:
    district = _district_from_message(message)
    df = database.get_risk_scores()
    if df is None:
        return {"answer": "Outlet risk scores are not generated yet.", "cards": [], "sources": []}
    rows = df[df["risk_band"].isin(["Critical", "High"])].copy()
    if district:
        rows = rows[rows["district"].astype(str).str.lower() == district.lower()]
    result = rows.sort_values("risk_score", ascending=False).head(8).fillna("").to_dict(orient="records")
    place = f" in {district}" if district else ""
    return {
        "answer": f"These are the urgent licensed outlets{place}. Prioritize Critical before High and verify the evidence factors before field action.",
        "cards": [{"title": f"Urgent Shops{place}", "type": "shops", "rows": result}],
        "sources": ["risk_scores", "daily_alerts"],
    }


def _answer_vendor(message: str) -> dict | None:
    vendor = _vendor_from_message(message)
    if not vendor:
        return None
    df = database.get_risk_scores()
    if df is None:
        return {"answer": "Risk scores are not generated yet.", "cards": [], "sources": []}
    row = df[df["vendor_code"].astype(str) == vendor]
    if row.empty:
        return {"answer": f"I could not find vendor {vendor} in the risk register.", "cards": [], "sources": ["risk_scores"]}
    explanation = explain_outlet(row.iloc[0].to_dict())
    factors = explanation.get("factor_breakdown", [])
    factor_text = "; ".join(item["explanation"] for item in factors[:3]) or "No factors available."
    return {
        "answer": f"Vendor {vendor} is {explanation['risk_band']} risk with score {float(explanation['risk_score']):.1f}. Main reasons: {factor_text}",
        "cards": [{"title": f"Why Vendor {vendor} Was Flagged", "type": "explanation", "rows": factors}],
        "sources": ["risk_scores", "explanation_engine"],
    }


def _answer_routes(message: str) -> dict:
    route_id = _route_from_message(message)
    df = database.get_route_watchlist()
    if df is None:
        return {"answer": "Route watchlist is not generated yet.", "cards": [], "sources": []}
    rows = df.copy()
    if route_id:
        rows = rows[rows["route_id"].astype(str) == route_id]
    result = rows.sort_values("route_risk_score", ascending=False).head(8).fillna("").to_dict(orient="records")
    if route_id and result:
        explanation = explain_route(result[0])
        return {
            "answer": f"{result[0]['route_name']} is {result[0]['risk_band']} risk. Recommended action: {result[0].get('recommended_action', 'Route surveillance')}.",
            "cards": [
                {"title": "Route Explanation", "type": "explanation", "rows": explanation.get("factor_breakdown", [])},
                {"title": "Route Record", "type": "routes", "rows": result},
            ],
            "sources": ["route_watchlist", "case_intelligence"],
        }
    return {
        "answer": "These are the highest-risk route corridors and check-post planning priorities.",
        "cards": [{"title": "Route Risk Watchlist", "type": "routes", "rows": result}],
        "sources": ["route_watchlist", "seizure_route_events"],
    }


def _answer_offenders(message: str) -> dict:
    district = _district_from_message(message)
    df = database.get_offender_profiles()
    cases = database.get_case_intelligence()
    if df is None:
        return {"answer": "Offender profiles are not generated yet.", "cards": [], "sources": []}
    rows = df.copy()
    if district and cases is not None and "offender_id" in cases.columns:
        ids = set(cases[cases["district"].astype(str).str.lower() == district.lower()]["offender_id"].astype(str))
        rows = rows[rows["offender_id"].astype(str).isin(ids)]
    result = rows.sort_values("repeat_score", ascending=False).head(8).fillna("").to_dict(orient="records")
    answer = "These are the repeat offender profiles with the strongest linkage patterns."
    if result:
        try:
            explanation = explain_offender(result[0])
            answer += f" Top profile {result[0]['offender_id']} links to kingpin {result[0].get('kingpin_id', 'pending')}."
            cards = [
                {"title": "Repeat Offenders", "type": "offenders", "rows": result},
                {"title": "Top Offender Explanation", "type": "explanation", "rows": explanation.get("factor_breakdown", [])},
            ]
        except Exception:
            cards = [{"title": "Repeat Offenders", "type": "offenders", "rows": result}]
    else:
        cards = [{"title": "Repeat Offenders", "type": "offenders", "rows": []}]
    return {"answer": answer, "cards": cards, "sources": ["offender_profiles", "case_intelligence", "entity_links"]}


def _answer_products(message: str) -> dict:
    df = database.get_product_compliance()
    if df is None:
        return {"answer": "Product compliance has not been generated yet. Run the daily scoring pipeline first.", "cards": [], "sources": []}
    terms = [token for token in re.findall(r"[A-Za-z0-9]{4,}", message) if token.lower() not in {"brand", "label", "product", "approval", "show", "find"}]
    rows = df.copy()
    for term in terms[:2]:
        if "brand_name" in rows.columns:
            rows = rows[rows["brand_name"].astype(str).str.contains(term, case=False, na=False)]
    if rows.empty:
        rows = df[df["approval_status"].astype(str).str.lower() == "approval not found"]
    result = rows.sort_values("product_risk_score", ascending=False).head(8).fillna("").to_dict(orient="records")
    return {
        "answer": "Product intelligence is based on brand master versus label approval matching. Treat approval-missing rows as verification targets, not confirmed violations.",
        "cards": [{"title": "Suspicious Product / Label Watchlist", "type": "products", "rows": result}],
        "sources": ["product_compliance", "label_master_exceptions"],
    }


def _route_message(message: str) -> dict:
    lower = message.lower()
    vendor_answer = _answer_vendor(message)
    if vendor_answer:
        return vendor_answer
    if any(word in lower for word in ["today", "briefing", "morning", "top 10", "daily"]):
        return _answer_daily()
    if any(word in lower for word in ["shop", "vendor", "outlet", "inspection", "inspect"]):
        return _answer_shops(message)
    if any(word in lower for word in ["route", "corridor", "checkpost", "check-post", "vehicle"]):
        return _answer_routes(message)
    if any(word in lower for word in ["offender", "kingpin", "family", "network", "repeat"]):
        return _answer_offenders(message)
    if any(word in lower for word in ["brand", "label", "product", "spurious", "approval"]):
        return _answer_products(message)
    return {
        "answer": "I can help with daily briefing, urgent shops, vendor explanations, route risk, repeat offenders, kingpin links, and product label mismatches. Ask a specific operational question.",
        "cards": [],
        "sources": [],
    }


def _store_chat(session_id: str, officer_id: str, message: str, response: dict) -> None:
    persistent.write_audit(
        actor=officer_id,
        action="chat_query",
        entity_type="chat_session",
        entity_id=session_id,
        details={"message": message, "sources": response.get("sources", [])},
    )
    client = service_client()
    if client is None:
        return
    try:
        client.upsert("chat_sessions", [{"session_id": session_id, "officer_id": officer_id, "title": message[:80]}], on_conflict="session_id")
        client.insert("chat_messages", [
            {"session_id": session_id, "officer_id": officer_id, "role": "user", "content": message},
            {
                "session_id": session_id,
                "officer_id": officer_id,
                "role": "assistant",
                "content": response.get("answer", ""),
                "cards": response.get("cards", []),
                "sources": response.get("sources", []),
            },
        ])
    except Exception:
        persistent.write_audit(
            actor="system",
            action="supabase_chat_store_failed",
            entity_type="chat_session",
            entity_id=session_id,
            details={"time": datetime.utcnow().isoformat()},
        )


@router.post("/message")
def chat_message(payload: ChatIn):
    session_id = payload.session_id or str(uuid4())
    response = _route_message(payload.message)
    response["session_id"] = session_id
    response["suggestions"] = [
        "What are today's top 10 high-risk locations?",
        "Which 5 shops need urgent inspection?",
        "Why was vendor 1711900 flagged?",
        "Show repeat offenders linked to YSR",
        "Show label approval mismatch risks",
    ]
    response["source_status"] = "tool_grounded_officer_copilot"
    _store_chat(session_id, payload.officer_id, payload.message, response)
    return response
