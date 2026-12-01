import io

import pytest
from fastapi.testclient import TestClient

from clausewise.api import create_app
from clausewise.store import ContractStore


@pytest.fixture
def client():
    return TestClient(create_app(store=ContractStore(), seed=True))


def test_seeded_contracts_are_listed(client):
    rows = client.get("/api/contracts").json()
    assert len(rows) == 6
    vendor = next(r for r in rows if r["filename"] == "03_vendor_services.txt")
    assert vendor["risk_counts"]["high"] == 3


def test_upload_analyze_search_ask_delete(client, sample_text):
    files = {"file": ("saas.txt", sample_text("01_saas_subscription.txt").encode(), "text/plain")}
    created = client.post("/api/contracts", files=files)
    assert created.status_code == 201
    body = created.json()
    cid = body["id"]
    assert body["analysis"]["terms"]["governing_law"]["value"] == "Massachusetts"

    hits = client.post(f"/api/contracts/{cid}/search", json={"query": "renewal notice"}).json()
    assert hits[0]["heading"] == "Term and Renewal" and hits[0]["contract_id"] == cid

    ans = client.post(f"/api/contracts/{cid}/ask", json={"question": "Can the customer cancel for convenience?"}).json()
    assert ans["citations"] and "ninety (90) days" in ans["answer"]

    assert client.delete(f"/api/contracts/{cid}").status_code == 204
    assert client.get(f"/api/contracts/{cid}").status_code == 404


def test_docx_upload(client):
    from docx import Document

    doc = Document()
    for line in ["CONSULTING AGREEMENT", "Effective March 3, 2026 between Alder Labs, Inc. and Birch Works LLC.",
                 "1. Fees", "Invoices are payable net 20.", "2. Governing Law",
                 "This Agreement is governed by the laws of the State of Oregon."]:
        doc.add_paragraph(line)
    buf = io.BytesIO()
    doc.save(buf)
    res = client.post("/api/contracts", files={"file": ("c.docx", buf.getvalue(),
                      "application/vnd.openxmlformats-officedocument.wordprocessingml.document")})
    terms = res.json()["analysis"]["terms"]
    assert terms["payment_net_days"]["value"] == 20 and terms["governing_law"]["value"] == "Oregon"


def test_rejects_unsupported_and_empty_files(client):
    assert client.post("/api/contracts", files={"file": ("x.exe", b"MZ....", "application/octet-stream")}).status_code == 415
    assert client.post("/api/contracts", files={"file": ("x.txt", b"tiny", "text/plain")}).status_code == 422


def test_cross_contract_search(client):
    hits = client.post("/api/search", json={"query": "uncapped liability all damages", "k": 3}).json()
    assert hits and all(h["contract_id"] for h in hits)


def test_validation_errors(client):
    assert client.post("/api/search", json={"query": "x"}).status_code == 422
    assert client.get("/api/contracts/nope").status_code == 404
