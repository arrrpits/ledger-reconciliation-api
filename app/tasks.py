"""Async statement import via Celery. Run a worker with:
   celery -A app.tasks worker --loglevel=info
Falls back to synchronous import when no broker is configured (see main.py)."""
import os
from celery import Celery

celery_app = Celery("ledger", broker=os.getenv("REDIS_URL", "redis://localhost:6379/0"))

@celery_app.task
def import_statement_task(account_id: int, csv_text: str) -> int:
    from .database import SessionLocal
    from .statement_import import import_statement_csv
    db = SessionLocal()
    try:
        return import_statement_csv(db, account_id, csv_text)
    finally:
        db.close()
