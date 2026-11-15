from pydantic import BaseModel, Field

class RegisterIn(BaseModel):
    email: str
    password: str = Field(min_length=8)

class LoginIn(BaseModel):
    email: str
    password: str

class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"

class AccountIn(BaseModel):
    name: str
    currency: str = "INR"
    opening_balance_paise: int = 0

class AccountOut(BaseModel):
    id: int
    name: str
    currency: str
    balance_paise: int
    model_config = {"from_attributes": True}

class TransactionIn(BaseModel):
    from_account_id: int
    to_account_id: int
    amount_paise: int = Field(gt=0)
    reference: str

class TransactionOut(BaseModel):
    id: int
    from_account_id: int
    to_account_id: int
    amount_paise: int
    reference: str
    status: str
    model_config = {"from_attributes": True}

class ReconciliationReport(BaseModel):
    matched: int
    unmatched: int
    duplicates: int
    unmatched_references: list[str]
