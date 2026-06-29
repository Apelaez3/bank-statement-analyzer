"""Category and categorization-rule CRUD routes plus categorization preview."""

from __future__ import annotations

from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, field_serializer
from sqlalchemy import select
from sqlalchemy.orm import Session

from bank_analyzer_backend.categorization import (
    CategorizationResult,
    categorize_transactions,
)
from bank_analyzer_backend.database import get_db_session
from bank_analyzer_backend.default_categories import seed_default_categories, seed_default_rules
from bank_analyzer_backend.models import (
    CategorizationRule,
    Category,
    Statement,
    Transaction,
)

router = APIRouter(prefix="/categories", tags=["categorization"])
rule_router = APIRouter(prefix="/categorization-rules", tags=["categorization"])

# ─── Schemas ────────────────────────────────────────────────────────────────


class CategoryCreate(BaseModel):
    name: str
    kind: str
    parent_id: str | None = None


class CategoryUpdate(BaseModel):
    name: str | None = None
    kind: str | None = None
    parent_id: str | None = None


class CategoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    kind: str
    parent_id: str | None


class RuleCreate(BaseModel):
    category_id: str
    name: str
    rule_type: str
    pattern: str
    priority: int = 100
    enabled: bool = True


class RuleUpdate(BaseModel):
    category_id: str | None = None
    name: str | None = None
    rule_type: str | None = None
    pattern: str | None = None
    priority: int | None = None
    enabled: bool | None = None


class RuleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    category_id: str
    name: str
    rule_type: str
    pattern: str
    priority: int
    enabled: bool


class CategorizationPreviewItem(BaseModel):
    model_config = ConfigDict(frozen=True)

    transaction_id: str
    description: str
    amount: Decimal
    assigned_category_id: str | None
    assigned_category_name: str | None
    source: str
    confidence: Decimal
    rule_id: str | None

    @field_serializer("amount", "confidence")
    def serialize_decimal(self, value: Decimal | None) -> str | None:
        return str(value) if value is not None else None


class CategorizationPreviewResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    statement_id: str
    total_transactions: int
    categorized_count: int
    uncategorized_count: int
    results: list[CategorizationPreviewItem]


class SeedResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    categories_created: int
    rules_created: int
    total_categories: int


# ─── Category CRUD ──────────────────────────────────────────────────────────


@router.get("", response_model=list[CategoryResponse])
def list_categories(
    session: Annotated[Session, Depends(get_db_session)],
    kind: str | None = None,
) -> list[CategoryResponse]:
    stmt = select(Category)
    if kind:
        stmt = stmt.where(Category.kind == kind)
    stmt = stmt.order_by(Category.kind, Category.name)
    categories = session.scalars(stmt).all()
    return [CategoryResponse.model_validate(c) for c in categories]


@router.post("", response_model=CategoryResponse, status_code=201)
def create_category(
    body: CategoryCreate,
    session: Annotated[Session, Depends(get_db_session)],
) -> CategoryResponse:
    # Check for duplicate
    existing = session.scalars(
        select(Category).where(Category.name == body.name, Category.kind == body.kind)
    ).first()
    if existing:
        raise HTTPException(status_code=409, detail="Category already exists.")

    if body.parent_id:
        parent = session.get(Category, body.parent_id)
        if parent is None:
            raise HTTPException(status_code=404, detail="Parent category not found.")

    category = Category(name=body.name, kind=body.kind, parent_id=body.parent_id)
    session.add(category)
    session.commit()
    session.refresh(category)
    return CategoryResponse.model_validate(category)


@router.get("/{category_id}", response_model=CategoryResponse)
def get_category(
    category_id: str,
    session: Annotated[Session, Depends(get_db_session)],
) -> CategoryResponse:
    category = session.get(Category, category_id)
    if category is None:
        raise HTTPException(status_code=404, detail="Category not found.")
    return CategoryResponse.model_validate(category)


@router.patch("/{category_id}", response_model=CategoryResponse)
def update_category(
    category_id: str,
    body: CategoryUpdate,
    session: Annotated[Session, Depends(get_db_session)],
) -> CategoryResponse:
    category = session.get(Category, category_id)
    if category is None:
        raise HTTPException(status_code=404, detail="Category not found.")

    update_data = body.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(category, field, value)

    session.commit()
    session.refresh(category)
    return CategoryResponse.model_validate(category)


@router.delete("/{category_id}", status_code=204)
def delete_category(
    category_id: str,
    session: Annotated[Session, Depends(get_db_session)],
) -> None:
    category = session.get(Category, category_id)
    if category is None:
        raise HTTPException(status_code=404, detail="Category not found.")

    # Check if category has associated transactions
    txn_count = session.scalar(
        select(Transaction.id).where(Transaction.category_id == category_id).limit(1)
    )
    if txn_count:
        raise HTTPException(
            status_code=409,
            detail="Cannot delete category with associated transactions.",
        )

    # Delete associated rules
    rules = session.scalars(
        select(CategorizationRule).where(CategorizationRule.category_id == category_id)
    ).all()
    for rule in rules:
        session.delete(rule)

    session.delete(category)
    session.commit()


@router.post("/seed", response_model=SeedResponse, status_code=201)
def seed_categories(
    session: Annotated[Session, Depends(get_db_session)],
) -> SeedResponse:
    """Seed default categories and rules."""
    categories = seed_default_categories(session)
    rules = seed_default_rules(session)
    session.commit()
    total = session.scalar(select(Category.id).limit(1000))  # noqa: F841
    all_cats = list(session.scalars(select(Category)).all())
    return SeedResponse(
        categories_created=len([c for c in categories if c not in all_cats]) or len(categories),
        rules_created=len(rules),
        total_categories=len(all_cats),
    )


# ─── Categorization Rule CRUD ──────────────────────────────────────────────


@rule_router.get("", response_model=list[RuleResponse])
def list_rules(
    session: Annotated[Session, Depends(get_db_session)],
    category_id: str | None = None,
    enabled: bool | None = None,
) -> list[RuleResponse]:
    stmt = select(CategorizationRule)
    if category_id:
        stmt = stmt.where(CategorizationRule.category_id == category_id)
    if enabled is not None:
        stmt = stmt.where(CategorizationRule.enabled == enabled)
    stmt = stmt.order_by(CategorizationRule.priority.asc())
    rules = session.scalars(stmt).all()
    return [RuleResponse.model_validate(r) for r in rules]


@rule_router.post("", response_model=RuleResponse, status_code=201)
def create_rule(
    body: RuleCreate,
    session: Annotated[Session, Depends(get_db_session)],
) -> RuleResponse:
    # Validate category exists
    category = session.get(Category, body.category_id)
    if category is None:
        raise HTTPException(status_code=404, detail="Category not found.")

    # Validate rule_type
    valid_types = {"exact", "keyword", "regex"}
    if body.rule_type not in valid_types:
        raise HTTPException(
            status_code=422,
            detail=f"rule_type must be one of: {', '.join(sorted(valid_types))}",
        )

    rule = CategorizationRule(
        category_id=body.category_id,
        name=body.name,
        rule_type=body.rule_type,
        pattern=body.pattern,
        priority=body.priority,
        enabled=body.enabled,
    )
    session.add(rule)
    session.commit()
    session.refresh(rule)
    return RuleResponse.model_validate(rule)


@rule_router.get("/{rule_id}", response_model=RuleResponse)
def get_rule(
    rule_id: str,
    session: Annotated[Session, Depends(get_db_session)],
) -> RuleResponse:
    rule = session.get(CategorizationRule, rule_id)
    if rule is None:
        raise HTTPException(status_code=404, detail="Rule not found.")
    return RuleResponse.model_validate(rule)


@rule_router.patch("/{rule_id}", response_model=RuleResponse)
def update_rule(
    rule_id: str,
    body: RuleUpdate,
    session: Annotated[Session, Depends(get_db_session)],
) -> RuleResponse:
    rule = session.get(CategorizationRule, rule_id)
    if rule is None:
        raise HTTPException(status_code=404, detail="Rule not found.")

    update_data = body.model_dump(exclude_unset=True)

    if "category_id" in update_data:
        category = session.get(Category, update_data["category_id"])
        if category is None:
            raise HTTPException(status_code=404, detail="Category not found.")

    if "rule_type" in update_data:
        valid_types = {"exact", "keyword", "regex"}
        if update_data["rule_type"] not in valid_types:
            raise HTTPException(
                status_code=422,
                detail=f"rule_type must be one of: {', '.join(sorted(valid_types))}",
            )

    for field, value in update_data.items():
        setattr(rule, field, value)

    session.commit()
    session.refresh(rule)
    return RuleResponse.model_validate(rule)


@rule_router.delete("/{rule_id}", status_code=204)
def delete_rule(
    rule_id: str,
    session: Annotated[Session, Depends(get_db_session)],
) -> None:
    rule = session.get(CategorizationRule, rule_id)
    if rule is None:
        raise HTTPException(status_code=404, detail="Rule not found.")
    session.delete(rule)
    session.commit()


# ─── Categorization Preview ────────────────────────────────────────────────


@router.get(
    "/preview/{statement_id}",
    response_model=CategorizationPreviewResponse,
)
def preview_categorization(
    statement_id: str,
    session: Annotated[Session, Depends(get_db_session)],
) -> CategorizationPreviewResponse:
    """Preview categorization results for a statement's transactions without persisting."""
    statement = session.get(Statement, statement_id)
    if statement is None:
        raise HTTPException(status_code=404, detail="Statement not found.")

    transactions = list(
        session.scalars(
            select(Transaction)
            .where(Transaction.statement_id == statement_id)
            .order_by(Transaction.transaction_date)
        ).all()
    )

    results: list[CategorizationResult] = categorize_transactions(
        session, transactions, respect_user_confirmed=True
    )

    items: list[CategorizationPreviewItem] = []
    for txn, result in zip(transactions, results, strict=True):
        items.append(
            CategorizationPreviewItem(
                transaction_id=txn.id,
                description=txn.description,
                amount=txn.amount,
                assigned_category_id=result.category_id,
                assigned_category_name=result.category_name,
                source=result.source,
                confidence=result.confidence,
                rule_id=result.rule_id,
            )
        )

    categorized_count = sum(1 for r in results if r.source != "uncategorized")
    return CategorizationPreviewResponse(
        statement_id=statement_id,
        total_transactions=len(transactions),
        categorized_count=categorized_count,
        uncategorized_count=len(transactions) - categorized_count,
        results=items,
    )


@router.post("/apply/{statement_id}", response_model=CategorizationPreviewResponse)
def apply_categorization_to_statement(
    statement_id: str,
    session: Annotated[Session, Depends(get_db_session)],
) -> CategorizationPreviewResponse:
    """Apply categorization to a statement's transactions and persist results."""
    from bank_analyzer_backend.categorization import apply_categorization

    statement = session.get(Statement, statement_id)
    if statement is None:
        raise HTTPException(status_code=404, detail="Statement not found.")

    transactions = list(
        session.scalars(
            select(Transaction)
            .where(Transaction.statement_id == statement_id)
            .order_by(Transaction.transaction_date)
        ).all()
    )

    results = apply_categorization(session, transactions, respect_user_confirmed=True)
    session.commit()

    items: list[CategorizationPreviewItem] = []
    for txn, result in zip(transactions, results, strict=True):
        items.append(
            CategorizationPreviewItem(
                transaction_id=txn.id,
                description=txn.description,
                amount=txn.amount,
                assigned_category_id=result.category_id,
                assigned_category_name=result.category_name,
                source=result.source,
                confidence=result.confidence,
                rule_id=result.rule_id,
            )
        )

    categorized_count = sum(1 for r in results if r.source != "uncategorized")
    return CategorizationPreviewResponse(
        statement_id=statement_id,
        total_transactions=len(transactions),
        categorized_count=categorized_count,
        uncategorized_count=len(transactions) - categorized_count,
        results=items,
    )
