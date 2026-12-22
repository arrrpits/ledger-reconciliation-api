# Ledger & Reconciliation API

A fintech-style backend service: a **double-entry ledger** with **idempotent
transaction posting** and **bank-statement reconciliation**, built with
FastAPI, PostgreSQL, SQLAlchemy, Celery/Redis and Docker.

## Why this project
It mirrors real payment-system problems: money must never be created or lost,
retried requests must never double-post, and internal records must reconcile
against external statements — with mismatches surfaced, not hidden.

## Web dashboard
Open http://127.0.0.1:8000/ after starting the server — a simple dashboard for login, accounts, sending money, statement upload and reconciliation (API docs remain at /docs).

## Features
- Web dashboard (single-page HTML/JS served by FastAPI)
- JWT auth (register/login), per-user accounts
- Double-entry transactions: every debit has an equal credit; legs sum to zero
- Money stored in paise (integer minor units) — no float rounding errors
- `Idempotency-Key` header: safe retries, never double-posts
- Insufficient-balance protection
- CSV statement import (async via Celery when Redis is configured)
- Reconciliation engine: matched / unmatched / duplicate detection + report
- Audit log for every posted transaction
- Tests (pytest) + GitHub Actions CI

## Run locally (SQLite, no Docker)
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn app.main:app --reload
# open http://127.0.0.1:8000/docs
```

## Run with Docker (PostgreSQL + Redis + worker)
```bash
docker compose up --build
```

## Try it
```bash
# 1. Register and grab the token
curl -X POST localhost:8000/auth/register -H 'Content-Type: application/json' \
  -d '{"email":"you@test.com","password":"password123"}'
# 2. Create two accounts (use the token)
curl -X POST localhost:8000/accounts -H "Authorization: Bearer <TOKEN>" \
  -H 'Content-Type: application/json' \
  -d '{"name":"Wallet","opening_balance_paise":100000}'
# 3. Post a transaction (note the Idempotency-Key — retry it, it won't double-post)
curl -X POST localhost:8000/transactions -H "Authorization: Bearer <TOKEN>" \
  -H 'Idempotency-Key: key-1' -H 'Content-Type: application/json' \
  -d '{"from_account_id":1,"to_account_id":2,"amount_paise":25000,"reference":"TXN-1"}'
# 4. Upload a statement and reconcile
curl -X POST localhost:8000/accounts/1/statement -H "Authorization: Bearer <TOKEN>" \
  -F file=@sample_statement.csv
curl -X POST localhost:8000/accounts/1/reconcile -H "Authorization: Bearer <TOKEN>"
```

## Tests
```bash
pytest -q
```

## Roadmap (your next steps)
- [ ] Alembic migrations instead of create_all
- [ ] Rate limiting + request logging middleware
- [ ] Webhook notifications on reconciliation mismatch
- [ ] Deploy (Render/Railway) and add the live URL here
- [ ] Load test: 10k statement rows, measure reconcile time
