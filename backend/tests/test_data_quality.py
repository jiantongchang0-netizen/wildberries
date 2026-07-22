from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import CampaignDailyStat


def test_data_quality_api_reports_anomaly_without_deleting_row(
    client: TestClient, auth_headers: dict[str, str], db: Session
) -> None:
    row = db.scalar(select(CampaignDailyStat).limit(1))
    assert row is not None
    row.spend = Decimal("-1")
    row.clicks = (row.impressions or 0) + 1
    row_id = row.id
    db.commit()

    response = client.get("/api/v1/data-quality", headers=auth_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "invalid"
    assert {issue["code"] for issue in body["issues"]} >= {
        "negative_spend",
        "clicks_exceed_impressions",
    }
    assert db.get(CampaignDailyStat, row_id) is not None


def test_reconciliation_keeps_unverified_platform_values_null(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    response = client.get("/api/v1/stats/reconciliation", headers=auth_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["currency"] == "RUB"
    assert body["spend_tax_treatment"] == "unknown"
    assert len(body["items"]) == 11
    assert all(item["platform_raw_value"] is None for item in body["items"])
