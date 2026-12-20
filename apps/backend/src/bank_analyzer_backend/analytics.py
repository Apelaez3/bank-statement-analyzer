"""Financial analytics engine.

Deterministic financial calculations using Decimal for precision.
Excluded transactions are omitted. Split transactions are handled correctly.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from bank_analyzer_backend.models import Category, Transaction, TransactionSplit

ZERO = Decimal("0.00")
TWO_PLACES = Decimal("0.01")


def _round(value: Decimal) -> Decimal:
    return value.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


@dataclass
class CategoryBreakdown:
    category_id: str | None
    category_name: str
    total: Decimal = ZERO
    count: int = 0
    percentage: Decimal = ZERO


@dataclass
class DailyPoint:
    date: date
    amount: Decimal = ZERO


@dataclass
class MerchantSummary:
    name: str
    total: Decimal = ZERO
    count: int = 0


@dataclass
class AnalyticsSummary:
    """Complete financial analytics for a set of transactions."""

    # Balances
    opening_balance: Decimal | None = None
    closing_balance: Decimal | None = None

    # Totals
    total_income: Decimal = ZERO
    total_expenses: Decimal = ZERO
    net_cash_flow: Decimal = ZERO
    savings_rate: Decimal = ZERO

    # Averages
    average_daily_spending: Decimal = ZERO
    period_days: int = 0

    # Counts
    transaction_count: int = 0
    currencies: set[str] = field(default_factory=set)
    income_count: int = 0
    expense_count: int = 0

    # Extremes
    largest_income: Decimal = ZERO
    largest_expense: Decimal = ZERO
    largest_income_description: str = ""
    largest_expense_description: str = ""

    # Special categories
    bank_fees: Decimal = ZERO
    uncategorized_amount: Decimal = ZERO
    uncategorized_count: int = 0

    # Confidence
    average_confidence: Decimal = ZERO
    low_confidence_count: int = 0

    # Breakdowns
    spending_by_category: list[CategoryBreakdown] = field(default_factory=list)
    income_by_category: list[CategoryBreakdown] = field(default_factory=list)
    daily_spending: list[DailyPoint] = field(default_factory=list)
    daily_income: list[DailyPoint] = field(default_factory=list)
    top_merchants: list[MerchantSummary] = field(default_factory=list)

    # Time patterns
    weekday_spending: dict[str, Decimal] = field(default_factory=dict)


def compute_analytics(
    session: Session,
    *,
    statement_id: str | None = None,
    account_id: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> AnalyticsSummary:
    """Compute financial analytics for a set of transactions.

    Only 'active' and 'split' status transactions are included.
    Excluded and duplicate transactions are omitted.
    """
    stmt = select(Transaction).where(Transaction.status.in_(["active", "split"]))

    if statement_id:
        stmt = stmt.where(Transaction.statement_id == statement_id)
    if account_id:
        stmt = stmt.where(Transaction.account_id == account_id)
    if date_from:
        stmt = stmt.where(Transaction.transaction_date >= date_from)
    if date_to:
        stmt = stmt.where(Transaction.transaction_date <= date_to)

    transactions = list(session.scalars(stmt).all())

    # Load categories for lookups
    categories = {c.id: c for c in session.scalars(select(Category)).all()}

    # Load splits for split transactions
    split_txn_ids = [t.id for t in transactions if t.status == "split"]
    splits: dict[str, list[TransactionSplit]] = defaultdict(list)
    if split_txn_ids:
        split_rows = session.scalars(
            select(TransactionSplit).where(TransactionSplit.transaction_id.in_(split_txn_ids))
        ).all()
        for s in split_rows:
            splits[s.transaction_id].append(s)

    return _calculate(transactions, categories, splits, date_from, date_to)


def _calculate(
    transactions: list[Transaction],
    categories: dict[str, Category],
    splits: dict[str, list[TransactionSplit]],
    date_from: date | None,
    date_to: date | None,
) -> AnalyticsSummary:
    result = AnalyticsSummary()
    result.transaction_count = len(transactions)

    if not transactions:
        return result
    result.currencies = {transaction.currency for transaction in transactions}

    # Determine period
    dates = [t.transaction_date for t in transactions if t.transaction_date]
    if dates:
        min_date = date_from or min(dates)
        max_date = date_to or max(dates)
        result.period_days = max(1, (max_date - min_date).days + 1)
    else:
        result.period_days = 1

    # Accumulators
    income_by_cat: dict[str | None, Decimal] = defaultdict(lambda: ZERO)
    income_count_by_cat: dict[str | None, int] = defaultdict(int)
    expense_by_cat: dict[str | None, Decimal] = defaultdict(lambda: ZERO)
    expense_count_by_cat: dict[str | None, int] = defaultdict(int)
    daily_spending_map: dict[date, Decimal] = defaultdict(lambda: ZERO)
    daily_income_map: dict[date, Decimal] = defaultdict(lambda: ZERO)
    merchant_totals: dict[str, Decimal] = defaultdict(lambda: ZERO)
    merchant_counts: dict[str, int] = defaultdict(int)
    weekday_map: dict[str, Decimal] = defaultdict(lambda: ZERO)
    confidence_sum = ZERO
    confidence_count = 0

    fees_category_names = {"fees & charges", "bank fees", "fees"}
    # Card payment categories are excluded from income/expense analysis
    payment_category_names = {"card payments", "transfers out", "transfers in"}

    for txn in transactions:
        amount = txn.amount

        # Confidence tracking
        if txn.categorization_confidence is not None:
            confidence_sum += txn.categorization_confidence
            confidence_count += 1
            if txn.categorization_confidence < Decimal("0.7"):
                result.low_confidence_count += 1

        # Check if this is a card payment / transfer (exclude from income/expense)
        cat_name_lower = ""
        if txn.category_id and txn.category_id in categories:
            cat_name_lower = categories[txn.category_id].name.lower()

        is_payment = cat_name_lower in payment_category_names

        # Determine if income or expense based on credit/debit or sign
        is_income = False
        if txn.credit_amount and txn.credit_amount > ZERO:
            is_income = True
        elif txn.debit_amount and txn.debit_amount > ZERO:
            is_income = False
        else:
            is_income = amount > ZERO

        # Override: if categorized as a payment, it's not really income
        if is_payment:
            is_income = False

        abs_amount = abs(amount)

        # Skip payments from spending/income analysis (they're debt payments)
        if is_payment:
            continue

        # Handle split transactions: use splits for category breakdown
        if txn.status == "split" and txn.id in splits:
            for split in splits[txn.id]:
                split_cat_id: str | None = split.category_id
                split_amount = abs(split.amount)
                if is_income:
                    income_by_cat[split_cat_id] += split_amount
                    income_count_by_cat[split_cat_id] += 1
                else:
                    expense_by_cat[split_cat_id] += split_amount
                    expense_count_by_cat[split_cat_id] += 1
        else:
            cat_id: str | None = txn.category_id
            if is_income:
                income_by_cat[cat_id] += abs_amount
                income_count_by_cat[cat_id] += 1
            else:
                expense_by_cat[cat_id] += abs_amount
                expense_count_by_cat[cat_id] += 1

        # Totals
        if is_income:
            result.total_income += abs_amount
            result.income_count += 1
            if abs_amount > result.largest_income:
                result.largest_income = abs_amount
                result.largest_income_description = txn.description
        else:
            result.total_expenses += abs_amount
            result.expense_count += 1
            if abs_amount > result.largest_expense:
                result.largest_expense = abs_amount
                result.largest_expense_description = txn.description

        # Daily tracking
        if txn.transaction_date:
            if is_income:
                daily_income_map[txn.transaction_date] += abs_amount
            else:
                daily_spending_map[txn.transaction_date] += abs_amount
            # Weekday
            day_name = txn.transaction_date.strftime("%A")
            if not is_income:
                weekday_map[day_name] += abs_amount

        # Merchant tracking
        merchant_name = txn.description[:50].strip()
        if not is_income:
            merchant_totals[merchant_name] += abs_amount
            merchant_counts[merchant_name] += 1

        # Bank fees detection
        if txn.category_id:
            cat = categories.get(txn.category_id)
            if cat and cat.name.lower() in fees_category_names:
                result.bank_fees += abs_amount

        # Uncategorized
        if txn.category_id is None and txn.status != "split":
            result.uncategorized_amount += abs_amount
            result.uncategorized_count += 1

    # Derived calculations
    result.total_income = _round(result.total_income)
    result.total_expenses = _round(result.total_expenses)
    result.net_cash_flow = _round(result.total_income - result.total_expenses)
    result.bank_fees = _round(result.bank_fees)
    result.uncategorized_amount = _round(result.uncategorized_amount)

    if result.total_income > ZERO:
        result.savings_rate = _round(
            (result.total_income - result.total_expenses) / result.total_income * Decimal("100")
        )
    else:
        result.savings_rate = ZERO

    if result.period_days > 0:
        result.average_daily_spending = _round(
            result.total_expenses / Decimal(str(result.period_days))
        )

    if confidence_count > 0:
        result.average_confidence = _round(confidence_sum / Decimal(str(confidence_count)))

    # Category breakdowns
    result.spending_by_category = _build_category_breakdown(
        expense_by_cat, expense_count_by_cat, result.total_expenses, categories
    )
    result.income_by_category = _build_category_breakdown(
        income_by_cat, income_count_by_cat, result.total_income, categories
    )

    # Daily series
    result.daily_spending = [
        DailyPoint(date=d, amount=_round(a)) for d, a in sorted(daily_spending_map.items())
    ]
    result.daily_income = [
        DailyPoint(date=d, amount=_round(a)) for d, a in sorted(daily_income_map.items())
    ]

    # Top merchants (by total, top 10)
    sorted_merchants = sorted(merchant_totals.items(), key=lambda x: x[1], reverse=True)[:10]
    result.top_merchants = [
        MerchantSummary(name=name, total=_round(total), count=merchant_counts[name])
        for name, total in sorted_merchants
    ]

    # Weekday spending
    result.weekday_spending = {day: _round(amt) for day, amt in weekday_map.items()}

    return result


def _build_category_breakdown(
    by_cat: dict[str | None, Decimal],
    count_by_cat: dict[str | None, int],
    total: Decimal,
    categories: dict[str, Category],
) -> list[CategoryBreakdown]:
    breakdowns: list[CategoryBreakdown] = []
    for cat_id, amount in sorted(by_cat.items(), key=lambda x: x[1], reverse=True):
        cat_name = "Uncategorized"
        if cat_id and cat_id in categories:
            cat_name = categories[cat_id].name
        pct = ZERO
        if total > ZERO:
            pct = _round(amount / total * Decimal("100"))
        breakdowns.append(
            CategoryBreakdown(
                category_id=cat_id,
                category_name=cat_name,
                total=_round(amount),
                count=count_by_cat[cat_id],
                percentage=pct,
            )
        )
    return breakdowns
