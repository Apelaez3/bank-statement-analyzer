"""Financial analytics API routes."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, field_serializer
from sqlalchemy.orm import Session

from bank_analyzer_backend.analytics import compute_analytics
from bank_analyzer_backend.database import get_db_session

router = APIRouter(prefix="/analytics", tags=["analytics"])


# ─── Response Schemas ───────────────────────────────────────────────────────


class CategoryBreakdownResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    category_id: str | None
    category_name: str
    total: Decimal
    count: int
    percentage: Decimal

    @field_serializer("total", "percentage")
    def serialize_decimal(self, value: Decimal) -> str:
        return str(value)


class DailyPointResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    date: date
    amount: Decimal

    @field_serializer("amount")
    def serialize_decimal(self, value: Decimal) -> str:
        return str(value)


class MerchantSummaryResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: str
    total: Decimal
    count: int

    @field_serializer("total")
    def serialize_decimal(self, value: Decimal) -> str:
        return str(value)


class AnalyticsResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    # Balances
    opening_balance: Decimal | None
    closing_balance: Decimal | None

    # Totals
    total_income: Decimal
    total_expenses: Decimal
    net_cash_flow: Decimal
    savings_rate: Decimal

    # Averages
    average_daily_spending: Decimal
    period_days: int

    # Counts
    transaction_count: int
    income_count: int
    expense_count: int

    # Extremes
    largest_income: Decimal
    largest_expense: Decimal
    largest_income_description: str
    largest_expense_description: str

    # Special
    bank_fees: Decimal
    uncategorized_amount: Decimal
    uncategorized_count: int

    # Confidence
    average_confidence: Decimal
    low_confidence_count: int

    # Breakdowns
    spending_by_category: list[CategoryBreakdownResponse]
    income_by_category: list[CategoryBreakdownResponse]
    daily_spending: list[DailyPointResponse]
    daily_income: list[DailyPointResponse]
    top_merchants: list[MerchantSummaryResponse]
    weekday_spending: dict[str, Decimal]

    @field_serializer(
        "total_income",
        "total_expenses",
        "net_cash_flow",
        "savings_rate",
        "average_daily_spending",
        "largest_income",
        "largest_expense",
        "bank_fees",
        "uncategorized_amount",
        "average_confidence",
        "opening_balance",
        "closing_balance",
    )
    def serialize_decimal(self, value: Decimal | None) -> str | None:
        return str(value) if value is not None else None

    @field_serializer("weekday_spending")
    def serialize_weekday(self, value: dict[str, Decimal]) -> dict[str, str]:
        return {k: str(v) for k, v in value.items()}


# ─── Endpoint ──────────────────────────────────────────────────────────────


@router.get("", response_model=AnalyticsResponse)
def get_analytics(
    session: Annotated[Session, Depends(get_db_session)],
    statement_id: str | None = None,
    account_id: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> AnalyticsResponse:
    """Get financial analytics summary with optional filters."""
    summary = compute_analytics(
        session,
        statement_id=statement_id,
        account_id=account_id,
        date_from=date_from,
        date_to=date_to,
    )

    return AnalyticsResponse(
        opening_balance=summary.opening_balance,
        closing_balance=summary.closing_balance,
        total_income=summary.total_income,
        total_expenses=summary.total_expenses,
        net_cash_flow=summary.net_cash_flow,
        savings_rate=summary.savings_rate,
        average_daily_spending=summary.average_daily_spending,
        period_days=summary.period_days,
        transaction_count=summary.transaction_count,
        income_count=summary.income_count,
        expense_count=summary.expense_count,
        largest_income=summary.largest_income,
        largest_expense=summary.largest_expense,
        largest_income_description=summary.largest_income_description,
        largest_expense_description=summary.largest_expense_description,
        bank_fees=summary.bank_fees,
        uncategorized_amount=summary.uncategorized_amount,
        uncategorized_count=summary.uncategorized_count,
        average_confidence=summary.average_confidence,
        low_confidence_count=summary.low_confidence_count,
        spending_by_category=[
            CategoryBreakdownResponse(
                category_id=c.category_id,
                category_name=c.category_name,
                total=c.total,
                count=c.count,
                percentage=c.percentage,
            )
            for c in summary.spending_by_category
        ],
        income_by_category=[
            CategoryBreakdownResponse(
                category_id=c.category_id,
                category_name=c.category_name,
                total=c.total,
                count=c.count,
                percentage=c.percentage,
            )
            for c in summary.income_by_category
        ],
        daily_spending=[
            DailyPointResponse(date=d.date, amount=d.amount) for d in summary.daily_spending
        ],
        daily_income=[
            DailyPointResponse(date=d.date, amount=d.amount) for d in summary.daily_income
        ],
        top_merchants=[
            MerchantSummaryResponse(name=m.name, total=m.total, count=m.count)
            for m in summary.top_merchants
        ],
        weekday_spending=summary.weekday_spending,
    )
