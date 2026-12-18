"""The calculator endpoints, the PDF, and the promise not to keep what people type."""

import json

import pytest
from fastapi.testclient import TestClient

import src.api.main as main
from src.api.main import app

client = TestClient(app)
BODY = {"basic": 1_000_000, "other_80c": 150_000, "tax_year": "2025-26"}


def test_calculate_returns_both_regimes_and_plain_insights():
    r = client.post("/api/tax/calculate", json=BODY)
    data = r.json()
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    assert data["new"]["total_tax"] == 0 and data["old"]["total_tax"] == 0 or data["better"] in {"new", "old", "same"}
    assert data["consult"] == "Consult a tax professional for your situation." and "not a filed return" in data["estimate_note"]
    assert data["insights"][0]["template"] and data["rules"]["sources"]


def test_unknown_fields_and_bad_numbers_are_rejected():
    assert client.post("/api/tax/calculate", json={"pan": "ABCDE1234F"}).status_code == 422     # no identifiers accepted
    assert client.post("/api/tax/calculate", json={"basic": -5}).status_code == 422
    assert client.post("/api/tax/calculate", json={"basic": "ten"}).status_code == 422
    assert client.post("/api/tax/calculate", json={"tax_year": "2022-23"}).status_code == 422
    assert "verified" in client.post("/api/tax/calculate", json={"tax_year": "2022-23"}).json()["detail"]
    assert client.post("/api/tax/calculate", json={"tax_year": "2024-25", "stcg_111a": 5000}).status_code == 422


def test_pdf_download():
    r = client.post("/api/tax/pdf", json={**BODY, "tds": 20_000})
    assert r.status_code == 200 and r.content.startswith(b"%PDF") and "attachment" in r.headers["content-disposition"]
    assert len(r.content) > 2_000


def test_years_listing_marks_how_each_year_was_checked():
    data = client.get("/api/tax/years").json()
    assert data["default"] == "2026-27" and {y["key"] for y in data["years"]} == {"2026-27", "2025-26", "2024-25", "2023-24"}
    assert {y["key"]: y["verification"] for y in data["years"]}["2025-26"] == "official"


def test_calculator_requires_signing_in():
    from src.api.auth import require_user
    saved = app.dependency_overrides.pop(require_user)
    try:
        assert TestClient(app).post("/api/tax/calculate", json=BODY).status_code == 401
    finally:
        app.dependency_overrides[require_user] = saved


def test_calculation_is_not_saved_anywhere(monkeypatch, tmp_path):
    from src.api import auth
    with auth.database() as db:
        before = [db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("conversations", "messages")]
    client.post("/api/tax/calculate", json={**BODY, "basic": 987_654})
    with auth.database() as db:
        after = [db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("conversations", "messages")]
    assert before == after
