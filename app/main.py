import os
from fastapi import FastAPI, Depends, HTTPException, Header, UploadFile, Query
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
import pathlib
from sqlalchemy.orm import Session
from .database import Base, engine, get_db
from .models import User, Account, Transaction
from .schemas import (RegisterIn, LoginIn, TokenOut, AccountIn, AccountOut,
                      TransactionIn, TransactionOut, ReconciliationReport)
from .auth import hash_password, verify_password, make_token, current_user
from .services import post_transaction, reconcile_account, InsufficientFunds
from .statement_import import import_statement_csv

Base.metadata.create_all(bind=engine)
STATIC_DIR = pathlib.Path(__file__).parent / "static"
app = FastAPI(title="Ledger & Reconciliation API",
              description="Double-entry ledger with idempotent posting and statement reconciliation.")

@app.get("/", include_in_schema=False)
def home():
    return FileResponse(STATIC_DIR / "index.html")

@app.get("/health")
def health():
    return {"status": "ok"}

@app.post("/auth/register", response_model=TokenOut, status_code=201)
def register(body: RegisterIn, db: Session = Depends(get_db)):
    if db.query(User).filter_by(email=body.email).first():
        raise HTTPException(409, "Email already registered")
    user = User(email=body.email, password_hash=hash_password(body.password))
    db.add(user); db.commit(); db.refresh(user)
    return TokenOut(access_token=make_token(user))

@app.post("/auth/login", response_model=TokenOut)
def login(body: LoginIn, db: Session = Depends(get_db)):
    user = db.query(User).filter_by(email=body.email).first()
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "Invalid credentials")
    return TokenOut(access_token=make_token(user))

@app.post("/accounts", response_model=AccountOut, status_code=201)
def create_account(body: AccountIn, user: User = Depends(current_user),
                   db: Session = Depends(get_db)):
    acct = Account(owner_id=user.id, name=body.name, currency=body.currency,
                   balance_paise=body.opening_balance_paise)
    db.add(acct); db.commit(); db.refresh(acct)
    return acct

@app.get("/accounts", response_model=list[AccountOut])
def list_accounts(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return db.query(Account).filter_by(owner_id=user.id).all()

@app.post("/transactions", response_model=TransactionOut, status_code=201)
def create_transaction(body: TransactionIn, user: User = Depends(current_user),
                       db: Session = Depends(get_db),
                       idempotency_key: str = Header(..., alias="Idempotency-Key")):
    try:
        return post_transaction(db, user.id, body.from_account_id, body.to_account_id,
                                body.amount_paise, body.reference, idempotency_key)
    except InsufficientFunds as e:
        raise HTTPException(422, str(e))
    except ValueError as e:
        raise HTTPException(404, str(e))

@app.get("/transactions", response_model=list[TransactionOut])
def list_transactions(user: User = Depends(current_user), db: Session = Depends(get_db),
                      limit: int = Query(20, le=100), offset: int = 0):
    account_ids = [a.id for a in db.query(Account).filter_by(owner_id=user.id)]
    return (db.query(Transaction)
              .filter(Transaction.from_account_id.in_(account_ids))
              .order_by(Transaction.id.desc()).limit(limit).offset(offset).all())

@app.post("/accounts/{account_id}/statement")
async def upload_statement(account_id: int, file: UploadFile,
                           user: User = Depends(current_user),
                           db: Session = Depends(get_db)):
    acct = db.get(Account, account_id)
    if acct is None or acct.owner_id != user.id:
        raise HTTPException(404, "Account not found")
    text = (await file.read()).decode()
    if os.getenv("REDIS_URL"):
        from .tasks import import_statement_task
        import_statement_task.delay(account_id, text)
        return {"status": "queued"}
    return {"status": "imported", "rows": import_statement_csv(db, account_id, text)}

@app.post("/accounts/{account_id}/reconcile", response_model=ReconciliationReport)
def reconcile(account_id: int, user: User = Depends(current_user),
              db: Session = Depends(get_db)):
    acct = db.get(Account, account_id)
    if acct is None or acct.owner_id != user.id:
        raise HTTPException(404, "Account not found")
    return reconcile_account(db, account_id)
