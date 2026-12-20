"""Deterministic aggregation helpers for AI features."""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, cast

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload
from sqlalchemy.sql.elements import ColumnElement

from bank_analyzer_backend.analytics import compute_analytics
from bank_analyzer_backend.models import Transaction

ZERO = Decimal("0.00")
TWO_PLACES = Decimal("0.01")
DISMISSED_AI_SUGGESTION = "ai_dismissed"


@dataclass(frozen=True)
class AiFilters:
    statement_id: str | None = None
    account_id: str | None = None
    date_from: date | None = None
    date_to: date | None = None


def normalize_merchant(description: str) -> str:
    text = description.lower()
    text = re.sub(r"\b(pos|pse|ach|web|compra|pago|ref|aut|no|num)\b", " ", text)
    text = re.sub(r"\d+", " ", text)
    text = re.sub(r"[^a-záéíóúñü\s*&.-]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:180] or "unknown"


def display_merchant(description: str) -> str:
    normalized = normalize_merchant(description)
    if normalized == "unknown":
        return "Unknown"
    return " ".join(word.capitalize() for word in normalized.split())


def eligible_for_classification() -> tuple[ColumnElement[bool], ...]:
    return (
        Transaction.status == "active",
        Transaction.category_id.is_(None),
        Transaction.user_confirmed.is_(False),
        Transaction.categorization_source.is_distinct_from(DISMISSED_AI_SUGGESTION),
    )


def load_ai_transactions(
    session: Session, filters: AiFilters, *, uncategorized_only: bool = False
) -> list[Transaction]:
    stmt = select(Transaction)
    if uncategorized_only:
        stmt = stmt.where(*eligible_for_classification())
    else:
        stmt = stmt.options(
            joinedload(Transaction.category), joinedload(Transaction.merchant_mapping)
        ).where(Transaction.status.in_(["active", "split"]))
    if filters.statement_id:
        stmt = stmt.where(Transaction.statement_id == filters.statement_id)
    if filters.account_id:
        stmt = stmt.where(Transaction.account_id == filters.account_id)
    if filters.date_from:
        stmt = stmt.where(Transaction.transaction_date >= filters.date_from)
    if filters.date_to:
        stmt = stmt.where(Transaction.transaction_date <= filters.date_to)
    stmt = stmt.order_by(Transaction.transaction_date.asc(), Transaction.created_at.asc())
    return list(session.scalars(stmt).all())


def month_filters(year: int, month: int, account_id: str | None = None) -> AiFilters:
    start = date(year, month, 1)
    end = date(year + 1, 1, 1) if month == 12 else date(year, month + 1, 1)
    return AiFilters(
        account_id=account_id, date_from=start, date_to=date.fromordinal(end.toordinal() - 1)
    )


def aggregate_financial_context(session: Session, filters: AiFilters) -> dict[str, Any]:
    summary = compute_analytics(
        session,
        statement_id=filters.statement_id,
        account_id=filters.account_id,
        date_from=filters.date_from,
        date_to=filters.date_to,
    )
    transactions = load_ai_transactions(session, filters)
    expenses = [txn for txn in transactions if _is_expense(txn)]
    category_totals: dict[str, Decimal] = defaultdict(lambda: ZERO)
    merchant_totals: dict[str, Decimal] = defaultdict(lambda: ZERO)
    monthly_totals: dict[str, Decimal] = defaultdict(lambda: ZERO)

    for txn in expenses:
        amount = abs(txn.amount)
        category = txn.category.name if txn.category else "Uncategorized"
        merchant = (
            txn.merchant_mapping.display_name
            if txn.merchant_mapping
            else display_merchant(txn.description)
        )
        category_totals[category] += amount
        merchant_totals[merchant] += amount
        if txn.transaction_date:
            monthly_totals[txn.transaction_date.strftime("%Y-%m")] += amount

    largest_expenses = sorted(expenses, key=lambda txn: abs(txn.amount), reverse=True)[:10]
    return {
        "period": _period_label(transactions, filters),
        "income": _money(summary.total_income),
        "expenses": _money(summary.total_expenses),
        "cash_flow": _money(summary.net_cash_flow),
        "savings_rate": _money(summary.savings_rate),
        "transaction_count": summary.transaction_count,
        "average_daily_spending": _money(summary.average_daily_spending),
        "categories": _top_decimal_map(category_totals, limit=12),
        "top_merchants": _top_decimal_map(merchant_totals, limit=10),
        "monthly_expenses": _ordered_decimal_map(monthly_totals),
        "largest_expenses": [
            {
                "date": txn.transaction_date.isoformat() if txn.transaction_date else None,
                "description": txn.description,
                "merchant": (
                    txn.merchant_mapping.display_name
                    if txn.merchant_mapping
                    else display_merchant(txn.description)
                ),
                "category": txn.category.name if txn.category else "Uncategorized",
                "amount": _money(abs(txn.amount)),
            }
            for txn in largest_expenses
        ],
        "recurring_expenses": _recurring_expenses(expenses),
        "unusual_spending": _unusual_spending(expenses),
        "data_quality": {
            "uncategorized_count": summary.uncategorized_count,
            "low_confidence_count": summary.low_confidence_count,
            "average_confidence": _money(summary.average_confidence),
        },
    }


def _is_expense(txn: Transaction) -> bool:
    if txn.debit_amount and txn.debit_amount > ZERO:
        return True
    if txn.credit_amount and txn.credit_amount > ZERO:
        return False
    return txn.amount < ZERO


def _period_label(transactions: list[Transaction], filters: AiFilters) -> str:
    dates = [txn.transaction_date for txn in transactions if txn.transaction_date]
    start = filters.date_from or (min(dates) if dates else None)
    end = filters.date_to or (max(dates) if dates else None)
    if start and end:
        return f"{start.isoformat()} to {end.isoformat()}"
    if start:
        return f"from {start.isoformat()}"
    if end:
        return f"through {end.isoformat()}"
    return "all available local data"


def _money(value: Decimal) -> str:
    return str(value.quantize(TWO_PLACES, rounding=ROUND_HALF_UP))


def _top_decimal_map(values: dict[str, Decimal], *, limit: int) -> dict[str, str]:
    return {
        key: _money(value)
        for key, value in sorted(values.items(), key=lambda item: item[1], reverse=True)[:limit]
    }


def _ordered_decimal_map(values: dict[str, Decimal]) -> dict[str, str]:
    return {key: _money(values[key]) for key in sorted(values)}


def _recurring_expenses(transactions: list[Transaction]) -> list[dict[str, Any]]:
    by_merchant: dict[str, list[Transaction]] = defaultdict(list)
    for txn in transactions:
        merchant = (
            txn.merchant_mapping.display_name
            if txn.merchant_mapping
            else display_merchant(txn.description)
        )
        by_merchant[merchant].append(txn)
    recurring = []
    for merchant, rows in by_merchant.items():
        dates = {txn.transaction_date for txn in rows if txn.transaction_date}
        if len(dates) < 2:
            continue
        amounts = [abs(txn.amount) for txn in rows]
        recurring.append(
            {
                "merchant": merchant,
                "count": len(rows),
                "average_amount": _money(sum(amounts, ZERO) / Decimal(str(len(amounts)))),
                "dates": sorted(d.isoformat() for d in dates),
            }
        )
    return sorted(recurring, key=lambda row: cast(int, row["count"]), reverse=True)[:10]


def _unusual_spending(transactions: list[Transaction]) -> list[dict[str, Any]]:
    if len(transactions) < 3:
        return []
    amounts = sorted(abs(txn.amount) for txn in transactions)
    median = amounts[len(amounts) // 2]
    threshold = median * Decimal("3")
    return [
        {
            "date": txn.transaction_date.isoformat() if txn.transaction_date else None,
            "description": txn.description,
            "amount": _money(abs(txn.amount)),
            "reason": f"amount is at least 3x median expense of {_money(median)}",
        }
        for txn in transactions
        if abs(txn.amount) >= threshold and abs(txn.amount) > ZERO
    ][:10]
