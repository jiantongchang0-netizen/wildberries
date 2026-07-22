from io import BytesIO

from fastapi.testclient import TestClient
from openpyxl import load_workbook


def test_pagination_and_auth(client: TestClient, auth_headers: dict[str, str]) -> None:
    assert client.get("/api/v1/products").status_code == 401
    response = client.get("/api/v1/products?page=1&page_size=2", headers=auth_headers)
    assert response.status_code == 200
    assert len(response.json()["items"]) == 2
    assert response.json()["total"] == 6


def test_complete_demo_flow(client: TestClient, auth_headers: dict[str, str]) -> None:
    parsed = client.post(
        "/api/v1/products/parse",
        headers=auth_headers,
        json={"inputs": ["https://www.wildberries.ru/catalog/345678901/detail.aspx?x=1"]},
    )
    assert parsed.status_code == 200
    assert parsed.json()[0]["nm_id"] == 345678901

    created = client.post(
        "/api/v1/products",
        headers=auth_headers,
        json={"inputs": ["345678901"], "ownership_type": "own"},
    )
    assert created.status_code == 201
    assert created.json()[0]["product"]["nm_id"] == 345678901

    synced = client.post("/api/v1/sync", headers=auth_headers, json={"mode": "demo"})
    assert synced.status_code == 200
    assert synced.json()["status"] == "success"

    dashboard = client.get("/api/v1/stats/dashboard", headers=auth_headers)
    assert dashboard.status_code == 200
    assert len(dashboard.json()["trend"]) == 30
    assert dashboard.json()["summary"]["roas"] is not None

    export = client.get("/api/v1/exports/excel", headers=auth_headers)
    assert export.status_code == 200
    workbook = load_workbook(BytesIO(export.content), read_only=True)
    assert workbook.sheetnames == [
        "Summary",
        "Products",
        "Campaigns",
        "Daily Statistics",
        "Search Clusters",
        "Competitor Observations",
        "Search Positions",
        "Recommendations",
        "Data Quality",
    ]

    csv_export = client.get("/api/v1/exports/csv", headers=auth_headers)
    assert csv_export.status_code == 200
    assert b"campaign_id" in csv_export.content
