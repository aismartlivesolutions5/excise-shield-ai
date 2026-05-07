from fastapi.testclient import TestClient

from backend.app.main import app


client = TestClient(app)


def test_health_and_overview():
    health = client.get("/api/v1/health")
    assert health.status_code == 200
    assert health.json()["status"] == "healthy"

    overview = client.get("/api/v1/dashboard/overview")
    assert overview.status_code == 200
    payload = overview.json()
    assert payload["total_retailers"] >= 4899
    assert payload["critical_alerts"] > 0


def test_daily_raid_plan_has_operational_fields():
    briefing = client.get("/api/v1/dashboard/daily-briefing")
    assert briefing.status_code == 200
    briefing_payload = briefing.json()
    assert len(briefing_payload["top_locations"]) == 10
    assert len(briefing_payload["urgent_shops"]) == 5
    assert briefing_payload["model_validation"]["confirmed_prediction_accuracy"]

    response = client.get("/api/v1/alerts/raid-plan?limit=5")
    assert response.status_code == 200
    payload = response.json()
    assert payload["plan_count"] == 5
    first = payload["plans"][0]
    for field in [
        "priority_rank",
        "station_name",
        "district",
        "entity_id",
        "expected_crime_type",
        "route_name",
        "checkpost_name",
        "linked_offender_id",
        "linked_kingpin_id",
        "evidence",
    ]:
        assert first.get(field)


def test_explainability_endpoints():
    retailer = client.get("/api/v1/explain/retailer/1711900")
    assert retailer.status_code == 200
    assert retailer.json()["factor_breakdown"]

    route = client.get("/api/v1/explain/route/R-INT-02")
    assert route.status_code == 200
    assert route.json()["factor_breakdown"]


def test_gis_products_auth_and_feedback_learning():
    gis = client.get("/api/v1/gis/layers")
    assert gis.status_code == 200
    assert gis.json()["type"] == "FeatureCollection"
    assert gis.json()["features"]

    products = client.get("/api/v1/products/summary")
    assert products.status_code == 200
    assert "products_scanned" in products.json()

    login = client.post(
        "/api/v1/auth/login",
        json={"officer_id": "TEST-OFFICER", "role": "station_officer", "station": "Test Station"},
    )
    assert login.status_code == 200
    assert login.json()["permissions"]

    learning = client.get("/api/v1/pilot/feedback-learning")
    assert learning.status_code == 200
    assert "feedback_count" in learning.json()


def test_officer_copilot_chat():
    response = client.post(
        "/api/v1/chat/message",
        json={"message": "What are today's top 10 high-risk locations?", "officer_id": "TEST-OFFICER"},
    )
    assert response.status_code == 200
    payload = response.json()
    assert "Today's enforcement briefing" in payload["answer"]
    assert payload["cards"]


def test_static_apps_are_served():
    dashboard = client.get("/app/")
    assert dashboard.status_code == 200
    assert "ExciseShield AI" in dashboard.text

    mobile = client.get("/mobile/")
    assert mobile.status_code == 200
    assert "ExciseShield Field" in mobile.text
