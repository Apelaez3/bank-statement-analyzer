"""Review and correction workflow routes.

Provides transaction listing with search/filter/sort/pagination,
inline editing, split, exclude/include, confirm, and audit trail.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, field_serializer
from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from bank_analyzer_backend.database import get_db_session
from bank_analyzer_backend.models import (
    Category,
    Transaction,
    TransactionSplit,
    User,
    UserCorrection,
)

router = APIRouter(prefix="/transactions", tags=["review"])

# ─── Schemas ────────────────────────────────────────────────────────────────


class TransactionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    statement_id: str
    account_id: str
    category_id: str | None
    category_name: str | None = None
    transaction_date: date | None
    posting_date: date | None
    description: str
    original_description: str | None
    debit_amount: Decimal | None
    credit_amount: Decimal | None
    amount: Decimal
    running_balance: Decimal | None
    currency: str
    reference: str | None
    categorization_source: str | None
    categorization_confidence: Decimal | None
    status: str
    user_confirmed: bool

    @field_serializer(
        "debit_amount",
        "credit_amount",
        "amount",
        "running_balance",
        "categorization_confidence",
    )
    def serialize_decimal(self, value: Decimal | None) -> str | None:
        return str(value) if value is not None else None


class TransactionListResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    transactions: list[TransactionResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class TransactionEditRequest(BaseModel):
    description: str | None = None
    transaction_date: date | None = None
    posting_date: date | None = None
    debit_amount: Decimal | None = None
    credit_amount: Decimal | None = None
    amount: Decimal | None = None
    category_id: str | None = None
    reference: str | None = None
    status: str | None = None
    user_confirmed: bool | None = None


class TransactionSplitRequest(BaseModel):
    splits: list[SplitItem]


class SplitItem(BaseModel):
    category_id: str
    amount: Decimal
    note: str | None = None

    @field_serializer("amount")
    def serialize_decimal(self, value: Decimal) -> str:
        return str(value)


# Fix forward reference
TransactionSplitRequest.model_rebuild()


class SplitResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    transaction_id: str
    category_id: str
    amount: Decimal
    note: str | None

    @field_serializer("amount")
    def serialize_decimal(self, value: Decimal) -> str:
        return str(value)


class CorrectionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    transaction_id: str
    field_name: str
    original_value: str | None
    corrected_value: str | None
    created_at: str | None = None


class BulkActionRequest(BaseModel):
    transaction_ids: list[str]


class BulkActionResponse(BaseModel):
    model_config = ConfigDict(frozen=True)
    updated_count: int


# ─── Helpers ────────────────────────────────────────────────────────────────


def _get_or_create_default_user(session: Session) -> User:
    """Get or create the default local user."""
    user = session.scalars(select(User).limit(1)).first()
    if user is None:
        user = User(display_name="Local user")
        session.add(user)
        session.flush()
    return user


def _record_correction(
    session: Session,
    user: User,
    transaction: Transaction,
    field_name: str,
    original_value: str | None,
    corrected_value: str | None,
) -> None:
    """Record a user correction for audit trail."""
    correction = UserCorrection(
        user_id=user.id,
        transaction_id=transaction.id,
        field_name=field_name,
        original_value=original_value,
        corrected_value=corrected_value,
    )
    session.add(correction)


def _txn_response(txn: Transaction) -> TransactionResponse:
    return TransactionResponse(
        id=txn.id,
        statement_id=txn.statement_id,
        account_id=txn.account_id,
        category_id=txn.category_id,
        category_name=txn.category.name if txn.category else None,
        transaction_date=txn.transaction_date,
        posting_date=txn.posting_date,
        description=txn.description,
        original_description=txn.original_description,
        debit_amount=txn.debit_amount,
        credit_amount=txn.credit_amount,
        amount=txn.amount,
        running_balance=txn.running_balance,
        currency=txn.currency,
        reference=txn.reference,
        categorization_source=txn.categorization_source,
        categorization_confidence=txn.categorization_confidence,
        status=txn.status,
        user_confirmed=txn.user_confirmed,
    )


# ─── Transaction List with Search/Filter/Sort/Pagination ───────────────────


@router.get("", response_model=TransactionListResponse)
def list_transactions(
    session: Annotated[Session, Depends(get_db_session)],
    statement_id: str | None = None,
    account_id: str | None = None,
    category_id: str | None = None,
    status: Annotated[str | None, Query()] = None,
    search: str | None = None,
    min_amount: Decimal | None = None,
    max_amount: Decimal | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    uncategorized: bool | None = None,
    low_confidence: bool | None = None,
    user_confirmed: bool | None = None,
    sort_by: str = "transaction_date",
    sort_order: str = "desc",
    page: int = 1,
    page_size: int = 50,
) -> TransactionListResponse:
    """List transactions with filtering, search, sorting, and pagination."""
    # Clamp page_size
    page_size = max(1, min(page_size, 200))
    page = max(1, page)

    stmt: Select[tuple[Transaction]] = select(Transaction)

    # Filters
    if statement_id:
        stmt = stmt.where(Transaction.statement_id == statement_id)
    if account_id:
        stmt = stmt.where(Transaction.account_id == account_id)
    if category_id:
        stmt = stmt.where(Transaction.category_id == category_id)
    if status:
        stmt = stmt.where(Transaction.status == status)
    if search:
        stmt = stmt.where(Transaction.description.ilike(f"%{search}%"))
    if min_amount is not None:
        stmt = stmt.where(Transaction.amount >= min_amount)
    if max_amount is not None:
        stmt = stmt.where(Transaction.amount <= max_amount)
    if date_from:
        stmt = stmt.where(Transaction.transaction_date >= date_from)
    if date_to:
        stmt = stmt.where(Transaction.transaction_date <= date_to)
    if uncategorized is True:
        stmt = stmt.where(Transaction.category_id.is_(None))
    if low_confidence is True:
        stmt = stmt.where(Transaction.categorization_confidence < Decimal("0.7"))
    if user_confirmed is not None:
        stmt = stmt.where(Transaction.user_confirmed == user_confirmed)

    # Count total
    count_stmt = select(func.count()).select_from(stmt.subquery())
    total = session.scalar(count_stmt) or 0

    # Sorting
    sort_column = getattr(Transaction, sort_by, Transaction.transaction_date)
    if sort_order == "asc":
        stmt = stmt.order_by(sort_column.asc())
    else:
        stmt = stmt.order_by(sort_column.desc())

    # Pagination
    offset = (page - 1) * page_size
    stmt = stmt.offset(offset).limit(page_size)

    transactions = list(session.scalars(stmt).all())
    total_pages = max(1, (total + page_size - 1) // page_size)

    return TransactionListResponse(
        transactions=[_txn_response(t) for t in transactions],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


# ─── Transaction Edit ──────────────────────────────────────────────────────


@router.get("/{transaction_id}", response_model=TransactionResponse)
def get_transaction(
    transaction_id: str,
    session: Annotated[Session, Depends(get_db_session)],
) -> TransactionResponse:
    txn = session.get(Transaction, transaction_id)
    if txn is None:
        raise HTTPException(status_code=404, detail="Transaction not found.")
    return _txn_response(txn)


@router.patch("/{transaction_id}", response_model=TransactionResponse)
def update_transaction(
    transaction_id: str,
    body: TransactionEditRequest,
    session: Annotated[Session, Depends(get_db_session)],
) -> TransactionResponse:
    """Edit a transaction with audit trail."""
    txn = session.get(Transaction, transaction_id)
    if txn is None:
        raise HTTPException(status_code=404, detail="Transaction not found.")

    user = _get_or_create_default_user(session)
    update_data = body.model_dump(exclude_unset=True)

    # Validate category exists if provided
    if "category_id" in update_data and update_data["category_id"] is not None:
        cat = session.get(Category, update_data["category_id"])
        if cat is None:
            raise HTTPException(status_code=404, detail="Category not found.")

    # Validate status
    valid_statuses = {"active", "excluded", "duplicate", "split"}
    if "status" in update_data and update_data["status"] not in valid_statuses:
        raise HTTPException(
            status_code=422,
            detail=f"status must be one of: {', '.join(sorted(valid_statuses))}",
        )

    # Record corrections and apply changes
    for field, new_value in update_data.items():
        old_value = getattr(txn, field)
        old_str = str(old_value) if old_value is not None else None
        new_str = str(new_value) if new_value is not None else None

        if old_str != new_str:
            _record_correction(session, user, txn, field, old_str, new_str)
            setattr(txn, field, new_value)

    # If category was changed by user, mark the source
    if "category_id" in update_data:
        txn.categorization_source = "user_correction"
        txn.categorization_confidence = Decimal("1.0000")

    # Mark as user_confirmed if explicitly set or if any field was corrected
    if "user_confirmed" in update_data:
        txn.user_confirmed = update_data["user_confirmed"]
    elif update_data:
        txn.user_confirmed = True

    session.commit()
    session.refresh(txn)
    return _txn_response(txn)


# ─── Transaction Split ─────────────────────────────────────────────────────


@router.post("/{transaction_id}/split", response_model=list[SplitResponse])
def split_transaction(
    transaction_id: str,
    body: TransactionSplitRequest,
    session: Annotated[Session, Depends(get_db_session)],
) -> list[SplitResponse]:
    """Split a transaction across multiple categories."""
    txn = session.get(Transaction, transaction_id)
    if txn is None:
        raise HTTPException(status_code=404, detail="Transaction not found.")

    # Validate splits sum to transaction amount
    total_split = sum(s.amount for s in body.splits)
    if total_split != txn.amount:
        raise HTTPException(
            status_code=422,
            detail=f"Split amounts ({total_split}) must equal transaction amount ({txn.amount}).",
        )

    # Validate each category exists
    for split_item in body.splits:
        cat = session.get(Category, split_item.category_id)
        if cat is None:
            raise HTTPException(
                status_code=404,
                detail=f"Category {split_item.category_id} not found.",
            )

    # Remove existing splits
    existing_splits = session.scalars(
        select(TransactionSplit).where(TransactionSplit.transaction_id == transaction_id)
    ).all()
    for existing in existing_splits:
        session.delete(existing)

    # Create new splits
    created: list[TransactionSplit] = []
    for split_item in body.splits:
        split = TransactionSplit(
            transaction_id=transaction_id,
            category_id=split_item.category_id,
            amount=split_item.amount,
            note=split_item.note,
        )
        session.add(split)
        created.append(split)

    txn.status = "split"
    txn.user_confirmed = True
    session.commit()
    for s in created:
        session.refresh(s)

    return [SplitResponse.model_validate(s) for s in created]


@router.get("/{transaction_id}/splits", response_model=list[SplitResponse])
def get_splits(
    transaction_id: str,
    session: Annotated[Session, Depends(get_db_session)],
) -> list[SplitResponse]:
    txn = session.get(Transaction, transaction_id)
    if txn is None:
        raise HTTPException(status_code=404, detail="Transaction not found.")
    splits = session.scalars(
        select(TransactionSplit).where(TransactionSplit.transaction_id == transaction_id)
    ).all()
    return [SplitResponse.model_validate(s) for s in splits]


# ─── Bulk Actions ──────────────────────────────────────────────────────────


@router.post("/bulk/exclude", response_model=BulkActionResponse)
def bulk_exclude(
    body: BulkActionRequest,
    session: Annotated[Session, Depends(get_db_session)],
) -> BulkActionResponse:
    """Exclude multiple transactions from analytics."""
    count = 0
    for txn_id in body.transaction_ids:
        txn = session.get(Transaction, txn_id)
        if txn and txn.status != "excluded":
            txn.status = "excluded"
            count += 1
    session.commit()
    return BulkActionResponse(updated_count=count)


@router.post("/bulk/include", response_model=BulkActionResponse)
def bulk_include(
    body: BulkActionRequest,
    session: Annotated[Session, Depends(get_db_session)],
) -> BulkActionResponse:
    """Re-include excluded transactions."""
    count = 0
    for txn_id in body.transaction_ids:
        txn = session.get(Transaction, txn_id)
        if txn and txn.status == "excluded":
            txn.status = "active"
            count += 1
    session.commit()
    return BulkActionResponse(updated_count=count)


@router.post("/bulk/confirm", response_model=BulkActionResponse)
def bulk_confirm(
    body: BulkActionRequest,
    session: Annotated[Session, Depends(get_db_session)],
) -> BulkActionResponse:
    """Mark multiple transactions as user-confirmed."""
    count = 0
    for txn_id in body.transaction_ids:
        txn = session.get(Transaction, txn_id)
        if txn and not txn.user_confirmed:
            txn.user_confirmed = True
            count += 1
    session.commit()
    return BulkActionResponse(updated_count=count)


# ─── Audit Trail ───────────────────────────────────────────────────────────


@router.get("/{transaction_id}/corrections", response_model=list[CorrectionResponse])
def get_corrections(
    transaction_id: str,
    session: Annotated[Session, Depends(get_db_session)],
) -> list[CorrectionResponse]:
    """Get the audit trail of corrections for a transaction."""
    txn = session.get(Transaction, transaction_id)
    if txn is None:
        raise HTTPException(status_code=404, detail="Transaction not found.")
    corrections = session.scalars(
        select(UserCorrection)
        .where(UserCorrection.transaction_id == transaction_id)
        .order_by(UserCorrection.created_at.desc())
    ).all()
    return [
        CorrectionResponse(
            id=c.id,
            transaction_id=c.transaction_id,
            field_name=c.field_name,
            original_value=c.original_value,
            corrected_value=c.corrected_value,
            created_at=str(c.created_at) if c.created_at else None,
        )
        for c in corrections
    ]
