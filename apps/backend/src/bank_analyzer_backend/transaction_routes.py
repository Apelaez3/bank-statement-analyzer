from datetime import date
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, field_serializer
from sqlalchemy import update
from sqlalchemy.orm import Session

from bank_analyzer_backend.categorization import categorize_transactions
from bank_analyzer_backend.database import get_db_session
from bank_analyzer_backend.document_analysis import DocumentInspection
from bank_analyzer_backend.extraction_routes import stored_pdf_path
from bank_analyzer_backend.models import Account, Statement, Transaction, UploadedFile, User
from bank_analyzer_backend.parser_adapters import generic_parser_adapter
from bank_analyzer_backend.transaction_parsing import ParsedTransaction as ParsedTxn
from bank_analyzer_backend.transaction_parsing import parse_transactions
from bank_analyzer_backend.upload_service import cached_upload_result

router = APIRouter(prefix="/uploads", tags=["transactions"])


class ParsedTransactionResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    transaction_date: date | None
    posting_date: date | None
    description: str
    debit: Decimal | None
    credit: Decimal | None
    amount: Decimal | None
    running_balance: Decimal | None
    reference: str | None
    currency: str | None
    source_page: int
    confidence: float
    raw_line: str
    duplicate_candidate: bool
    pending: bool
    reversed: bool
    requires_review: bool

    @field_serializer("debit", "credit", "amount", "running_balance")
    def serialize_decimal(self, value: Decimal | None) -> str | None:
        return str(value) if value is not None else None


class TransactionPreviewResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    uploaded_file_id: str
    transaction_count: int
    review_count: int
    transactions: list[ParsedTransactionResponse]


@router.get("/{uploaded_file_id}/transactions/preview", response_model=TransactionPreviewResponse)
def preview_transactions(
    uploaded_file_id: str,
    session: Annotated[Session, Depends(get_db_session)],
) -> TransactionPreviewResponse:
    uploaded = session.get(UploadedFile, uploaded_file_id)
    if uploaded is None:
        raise HTTPException(status_code=404, detail="Uploaded file was not found.")
    cached = cached_upload_result(session, uploaded.id)
    if cached is not None:
        return TransactionPreviewResponse.model_validate(cached["preview"])
    inspection = generic_parser_adapter.inspect(stored_pdf_path(uploaded))
    return preview_response(uploaded.id, parse_transactions(inspection))


def preview_response(file_id: str, parsed: list[ParsedTxn]) -> TransactionPreviewResponse:
    transactions = [ParsedTransactionResponse(**transaction.__dict__) for transaction in parsed]
    return TransactionPreviewResponse(
        uploaded_file_id=file_id,
        transaction_count=len(transactions),
        review_count=sum(1 for transaction in transactions if transaction.requires_review),
        transactions=transactions,
    )


class CommitResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    uploaded_file_id: str
    statement_id: str
    account_id: str
    committed_count: int


def _get_or_create_default_user(session: Session) -> User:
    user = session.query(User).first()
    if user is None:
        user = User(display_name="Local user")
        session.add(user)
        session.flush()
    return user


def _get_or_create_account(
    session: Session, user: User, institution: str | None, currency: str
) -> Account:
    institution_name = institution or "Unknown Bank"
    account = (
        session.query(Account)
        .filter(Account.user_id == user.id, Account.institution_name == institution_name)
        .first()
    )
    if account is None:
        account = Account(
            user_id=user.id,
            institution_name=institution_name,
            currency=currency,
        )
        session.add(account)
        session.flush()
    return account


@router.post("/{uploaded_file_id}/transactions/commit", response_model=CommitResponse)
def commit_transactions(
    uploaded_file_id: str,
    session: Annotated[Session, Depends(get_db_session)],
) -> CommitResponse:
    uploaded = session.get(UploadedFile, uploaded_file_id)
    if uploaded is None:
        raise HTTPException(status_code=404, detail="Uploaded file was not found.")

    existing = existing_import(session, uploaded)
    if existing is not None:
        return existing

    inspection = generic_parser_adapter.inspect(stored_pdf_path(uploaded))
    result = persist_statement(session, uploaded, inspection, parse_transactions(inspection))
    session.commit()
    return result


def existing_import(session: Session, uploaded: UploadedFile) -> CommitResponse | None:
    statement = session.get(Statement, uploaded.statement_id) if uploaded.statement_id else None
    if statement is None:
        return None
    return CommitResponse(
        uploaded_file_id=uploaded.id,
        statement_id=statement.id,
        account_id=statement.account_id,
        committed_count=session.query(Transaction).filter_by(statement_id=statement.id).count(),
    )


def persist_statement(
    session: Session,
    uploaded: UploadedFile,
    inspection: DocumentInspection,
    parsed: list[ParsedTxn],
) -> CommitResponse:
    # Take the write lock before checking again, including when a legacy commit races a job.
    session.execute(
        update(UploadedFile)
        .where(UploadedFile.id == uploaded.id)
        .values(status=UploadedFile.status)
    )
    session.refresh(uploaded)
    existing = existing_import(session, uploaded)
    if existing is not None:
        return existing

    currency = inspection.probable_currency or "COP"
    user = _get_or_create_default_user(session)
    account = _get_or_create_account(session, user, inspection.probable_bank_identifier, currency)

    # Derive period from transactions
    dates = [t.transaction_date for t in parsed if t.transaction_date]
    period_start = min(dates) if dates else None
    period_end = max(dates) if dates else None

    statement = Statement(
        account_id=account.id,
        period_start=period_start,
        period_end=period_end,
        currency=currency,
        status="committed",
    )
    session.add(statement)
    session.flush()

    # Link uploaded file to statement
    uploaded.statement_id = statement.id
    uploaded.status = "processed"

    committed_txns = []
    for txn in parsed:
        db_txn = Transaction(
            statement_id=statement.id,
            account_id=account.id,
            transaction_date=txn.transaction_date,
            posting_date=txn.posting_date,
            description=txn.description,
            original_description=txn.description,
            debit_amount=txn.debit,
            credit_amount=txn.credit,
            amount=txn.amount or Decimal("0"),
            running_balance=txn.running_balance,
            currency=txn.currency or currency,
            reference=txn.reference,
            source_page=txn.source_page,
            extraction_confidence=Decimal(str(txn.confidence)),
            status="active",
        )
        session.add(db_txn)
        committed_txns.append(db_txn)

    results = categorize_transactions(session, committed_txns, respect_user_confirmed=False)
    for txn_obj, result in zip(committed_txns, results, strict=True):
        if result.category_id:
            txn_obj.category_id = result.category_id
            txn_obj.categorization_source = result.source
            txn_obj.categorization_confidence = result.confidence

    return CommitResponse(
        uploaded_file_id=uploaded.id,
        statement_id=statement.id,
        account_id=account.id,
        committed_count=len(parsed),
    )


# --- Manual income entry ---

from bank_analyzer_backend.models import Category  # noqa: E402

manual_router = APIRouter(prefix="/income", tags=["income"])


class IncomeEntry(BaseModel):
    model_config = ConfigDict(frozen=True)

    date: date
    amount: Decimal
    description: str


class IncomeResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    transaction_date: str
    description: str
    amount: str
    category_name: str


@manual_router.post("", response_model=IncomeResponse, status_code=201)
def add_income(
    entry: IncomeEntry,
    session: Annotated[Session, Depends(get_db_session)],
) -> IncomeResponse:
    user = _get_or_create_default_user(session)
    account = _get_or_create_account(session, user, "Manual Entry", "COP")

    # Find or create a statement for manual entries
    statement = (
        session.query(Statement)
        .filter(Statement.account_id == account.id, Statement.status == "manual")
        .first()
    )
    if statement is None:
        statement = Statement(
            account_id=account.id,
            currency="COP",
            status="manual",
        )
        session.add(statement)
        session.flush()

    # Find "Salary" category or first income category
    salary_cat = session.query(Category).filter(Category.name == "Salary").first()
    cat_id = salary_cat.id if salary_cat else None

    txn = Transaction(
        statement_id=statement.id,
        account_id=account.id,
        transaction_date=entry.date,
        description=entry.description,
        original_description=entry.description,
        debit_amount=None,
        credit_amount=entry.amount,
        amount=entry.amount,
        currency="COP",
        category_id=cat_id,
        categorization_source="manual",
        categorization_confidence=Decimal("1.0000"),
        extraction_confidence=Decimal("1.0000"),
        status="active",
        user_confirmed=True,
    )
    session.add(txn)
    session.commit()

    return IncomeResponse(
        id=txn.id,
        transaction_date=str(txn.transaction_date),
        description=txn.description,
        amount=str(txn.amount),
        category_name="Salary" if salary_cat else "Uncategorized",
    )


# --- Manual expense entry ---

expense_router = APIRouter(prefix="/expenses", tags=["expenses"])


class ExpenseEntry(BaseModel):
    model_config = ConfigDict(frozen=True)

    date: date
    amount: Decimal
    description: str
    category_id: str | None = None


class ExpenseResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    transaction_date: str
    description: str
    amount: str
    category_name: str | None


@expense_router.post("", response_model=ExpenseResponse, status_code=201)
def add_expense(
    entry: ExpenseEntry,
    session: Annotated[Session, Depends(get_db_session)],
) -> ExpenseResponse:
    user = _get_or_create_default_user(session)
    account = _get_or_create_account(session, user, "Manual Entry", "COP")

    # Find or create a statement for manual entries
    statement = (
        session.query(Statement)
        .filter(Statement.account_id == account.id, Statement.status == "manual")
        .first()
    )
    if statement is None:
        statement = Statement(
            account_id=account.id,
            currency="COP",
            status="manual",
        )
        session.add(statement)
        session.flush()

    # Resolve category
    cat_id = entry.category_id
    cat_name: str | None = None
    if cat_id:
        cat = session.query(Category).filter(Category.id == cat_id).first()
        if cat:
            cat_name = cat.name
        else:
            cat_id = None

    expense_amount = abs(entry.amount)
    txn = Transaction(
        statement_id=statement.id,
        account_id=account.id,
        transaction_date=entry.date,
        description=entry.description,
        original_description=entry.description,
        debit_amount=expense_amount,
        credit_amount=None,
        amount=-expense_amount,
        currency="COP",
        category_id=cat_id,
        categorization_source="manual" if cat_id else None,
        categorization_confidence=Decimal("1.0000") if cat_id else None,
        extraction_confidence=Decimal("1.0000"),
        status="active",
        user_confirmed=bool(cat_id),
    )
    session.add(txn)
    session.flush()

    # Auto-categorize if no category provided
    if not cat_id:
        from bank_analyzer_backend.categorization import categorize_transactions

        results = categorize_transactions(session, [txn], respect_user_confirmed=False)
        if results and results[0].category_id:
            txn.category_id = results[0].category_id
            txn.categorization_source = results[0].source
            txn.categorization_confidence = results[0].confidence
            cat_name = results[0].category_name

    session.commit()

    return ExpenseResponse(
        id=txn.id,
        transaction_date=str(txn.transaction_date),
        description=txn.description,
        amount=str(txn.amount),
        category_name=cat_name,
    )
