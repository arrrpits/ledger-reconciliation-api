import csv
import io
from sqlalchemy.orm import Session
from .models import StatementLine

def import_statement_csv(db: Session, account_id: int, csv_text: str) -> int:
    """Expected CSV columns: reference,amount_paise"""
    count = 0
    for row in csv.DictReader(io.StringIO(csv_text)):
        db.add(StatementLine(account_id=account_id,
                             reference=row["reference"].strip(),
                             amount_paise=int(row["amount_paise"])))
        count += 1
    db.commit()
    return count
