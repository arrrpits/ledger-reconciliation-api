from sqlalchemy.orm import Session
from .models import Account, Transaction, LedgerEntry, StatementLine, AuditLog

class InsufficientFunds(Exception):
    pass

def post_transaction(db: Session, user_id: int, from_id: int, to_id: int,
                     amount_paise: int, reference: str, idempotency_key: str) -> Transaction:
    """Post a double-entry transaction. Safe to retry with the same idempotency key."""
    existing = db.query(Transaction).filter_by(idempotency_key=idempotency_key).first()
    if existing:
        return existing  # idempotent replay: never double-post

    src = db.get(Account, from_id)
    dst = db.get(Account, to_id)
    if src is None or dst is None:
        raise ValueError("Account not found")
    if src.balance_paise < amount_paise:
        raise InsufficientFunds("Insufficient balance")

    txn = Transaction(from_account_id=from_id, to_account_id=to_id,
                      amount_paise=amount_paise, reference=reference,
                      idempotency_key=idempotency_key)
    db.add(txn)
    db.flush()
    # Double-entry legs: debit source, credit destination. Sum is always zero.
    db.add_all([
        LedgerEntry(transaction_id=txn.id, account_id=from_id, amount_paise=-amount_paise),
        LedgerEntry(transaction_id=txn.id, account_id=to_id, amount_paise=amount_paise),
    ])
    src.balance_paise -= amount_paise
    dst.balance_paise += amount_paise
    db.add(AuditLog(user_id=user_id, action="transaction.posted",
                    detail=f"txn={txn.id} ref={reference} amount_paise={amount_paise}"))
    db.commit()
    db.refresh(txn)
    return txn

def reconcile_account(db: Session, account_id: int) -> dict:
    """Match unmatched statement lines to posted transactions by reference + amount."""
    matched = duplicates = 0
    unmatched_refs: list[str] = []
    seen_refs: set[str] = set()
    lines = (db.query(StatementLine)
               .filter_by(account_id=account_id, status="unmatched").all())
    for line in lines:
        if line.reference in seen_refs:
            line.status = "duplicate"
            duplicates += 1
            continue
        seen_refs.add(line.reference)
        txn = (db.query(Transaction)
                 .filter(Transaction.reference == line.reference,
                         Transaction.amount_paise == abs(line.amount_paise),
                         Transaction.status == "posted")
                 .first())
        if txn:
            line.status = "matched"
            line.matched_transaction_id = txn.id
            txn.status = "reconciled"
            matched += 1
        else:
            unmatched_refs.append(line.reference)
    db.commit()
    return {"matched": matched, "unmatched": len(unmatched_refs),
            "duplicates": duplicates, "unmatched_references": unmatched_refs}
