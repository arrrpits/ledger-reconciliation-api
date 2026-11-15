import os
os.environ["DATABASE_URL"] = "sqlite:///./test_ledger.db"
from fastapi.testclient import TestClient
from app.main import app
from app.database import Base, engine

Base.metadata.drop_all(bind=engine)
Base.metadata.create_all(bind=engine)
client = TestClient(app)

def auth_headers():
    r = client.post("/auth/register", json={"email": "a@test.com", "password": "password123"})
    if r.status_code == 409:
        r = client.post("/auth/login", json={"email": "a@test.com", "password": "password123"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}

def make_accounts(h):
    a = client.post("/accounts", headers=h, json={"name": "Wallet", "opening_balance_paise": 100000}).json()
    b = client.post("/accounts", headers=h, json={"name": "Merchant"}).json()
    return a, b

def test_health():
    assert client.get("/health").json() == {"status": "ok"}

def test_double_entry_and_idempotency():
    h = auth_headers()
    a, b = make_accounts(h)
    payload = {"from_account_id": a["id"], "to_account_id": b["id"],
               "amount_paise": 25000, "reference": "TXN-1"}
    r1 = client.post("/transactions", headers={**h, "Idempotency-Key": "key-1"}, json=payload)
    r2 = client.post("/transactions", headers={**h, "Idempotency-Key": "key-1"}, json=payload)
    assert r1.status_code == 201 and r2.status_code == 201
    assert r1.json()["id"] == r2.json()["id"]  # retry did not double-post
    accounts = {x["id"]: x for x in client.get("/accounts", headers=h).json()}
    assert accounts[a["id"]]["balance_paise"] == 75000
    assert accounts[b["id"]]["balance_paise"] == 25000

def test_insufficient_funds():
    h = auth_headers()
    a, b = make_accounts(h)
    r = client.post("/transactions", headers={**h, "Idempotency-Key": "key-big"},
                    json={"from_account_id": b["id"], "to_account_id": a["id"],
                          "amount_paise": 999999, "reference": "TXN-BIG"})
    assert r.status_code == 422

def test_reconciliation():
    h = auth_headers()
    a, b = make_accounts(h)
    client.post("/transactions", headers={**h, "Idempotency-Key": "key-rec"},
                json={"from_account_id": a["id"], "to_account_id": b["id"],
                      "amount_paise": 10000, "reference": "TXN-REC"})
    csv_text = "reference,amount_paise\nTXN-REC,-10000\nTXN-REC,-10000\nTXN-MISSING,-5000\n"
    r = client.post(f"/accounts/{a['id']}/statement", headers=h,
                    files={"file": ("stmt.csv", csv_text, "text/csv")})
    assert r.json()["rows"] == 3
    report = client.post(f"/accounts/{a['id']}/reconcile", headers=h).json()
    assert report == {"matched": 1, "unmatched": 1, "duplicates": 1,
                      "unmatched_references": ["TXN-MISSING"]}
