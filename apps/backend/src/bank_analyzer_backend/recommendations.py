"""Deterministic recommendation rules for local financial observations."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from bank_analyzer_backend.analytics import AnalyticsSummary, compute_analytics
from bank_analyzer_backend.config import Settings
from bank_analyzer_backend.models import Transaction, ValidationResult

ZERO = Decimal("0.00")
ONE_HUNDRED = Decimal("100")
TWO_PLACES = Decimal("0.01")


def _money(value: Decimal) -> str:
    return str(value.quantize(TWO_PLACES, rounding=ROUND_HALF_UP))


def _percent(value: Decimal) -> str:
    return str(value.quantize(TWO_PLACES, rounding=ROUND_HALF_UP))


def _ratio(numerator: Decimal, denominator: Decimal) -> Decimal:
    if denominator <= ZERO:
        return ZERO
    return numerator / denominator * ONE_HUNDRED


def _normalize_description(description: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"\d+", "", description.lower())).strip()


def _is_expense(txn: Transaction) -> bool:
    if txn.debit_amount and txn.debit_amount > ZERO:
        return True
    if txn.credit_amount and txn.credit_amount > ZERO:
        return False
    return txn.amount < ZERO


@dataclass(frozen=True)
class RecommendationThresholds:
    high_category_percent: Decimal
    spending_increase_percent: Decimal
    high_bank_fee_percent: Decimal
    high_bank_fee_amount: Decimal
    cash_withdrawal_count: int
    debt_ratio_percent: Decimal
    uncategorized_percent: Decimal
    unusual_merchant_percent: Decimal
    low_quality_percent: Decimal

    @classmethod
    def from_settings(cls, settings: Settings) -> RecommendationThresholds:
        return cls(
            high_category_percent=Decimal(str(settings.recommendation_high_category_percent)),
            spending_increase_percent=Decimal(
                str(settings.recommendation_spending_increase_percent)
            ),
            high_bank_fee_percent=Decimal(str(settings.recommendation_high_bank_fee_percent)),
            high_bank_fee_amount=Decimal(str(settings.recommendation_high_bank_fee_amount)),
            cash_withdrawal_count=settings.recommendation_cash_withdrawal_count,
            debt_ratio_percent=Decimal(str(settings.recommendation_debt_ratio_percent)),
            uncategorized_percent=Decimal(str(settings.recommendation_uncategorized_percent)),
            unusual_merchant_percent=Decimal(str(settings.recommendation_unusual_merchant_percent)),
            low_quality_percent=Decimal(str(settings.recommendation_low_quality_percent)),
        )


@dataclass(frozen=True)
class Recommendation:
    rule_id: str
    priority: str
    title: str
    explanation: str
    supporting_calculation: str
    values: dict[str, str]
    source_period: str
    suggested_action: str
    disclaimer_category: str


def generate_recommendations(
    session: Session,
    settings: Settings,
    *,
    statement_id: str | None = None,
    account_id: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    thresholds: RecommendationThresholds | None = None,
) -> list[Recommendation]:
    """Generate traceable local recommendations from persisted transactions."""
    active_thresholds = thresholds or RecommendationThresholds.from_settings(settings)
    summary = compute_analytics(
        session,
        statement_id=statement_id,
        account_id=account_id,
        date_from=date_from,
        date_to=date_to,
    )
    transactions = _load_transactions(
        session,
        statement_id=statement_id,
        account_id=account_id,
        date_from=date_from,
        date_to=date_to,
    )
    source_period = _source_period(transactions, date_from, date_to)

    recommendations = [
        rec
        for rec in [
            _expenses_greater_than_income(summary, source_period),
            _declining_balance(transactions, source_period),
            _high_category_concentration(summary, active_thresholds, source_period),
            _spending_increase(summary, active_thresholds, source_period),
            _high_bank_fees(summary, active_thresholds, source_period),
            _frequent_cash_withdrawals(transactions, active_thresholds, source_period),
            _duplicate_charge_candidates(transactions, source_period),
            _recurring_subscription_candidates(transactions, source_period),
            _high_debt_payment_ratio(summary, transactions, active_thresholds, source_period),
            _many_uncategorized(summary, active_thresholds, source_period),
            _unusual_merchant_frequency(summary, active_thresholds, source_period),
            _low_data_quality(summary, active_thresholds, source_period),
            _unreconciled_statements(
                session,
                statement_id=statement_id,
                account_id=account_id,
                source_period=source_period,
            ),
        ]
        if rec is not None
    ]
    priority_rank = {"high": 0, "medium": 1, "low": 2}
    return sorted(recommendations, key=lambda rec: (priority_rank[rec.priority], rec.rule_id))


def _load_transactions(
    session: Session,
    *,
    statement_id: str | None,
    account_id: str | None,
    date_from: date | None,
    date_to: date | None,
) -> list[Transaction]:
    stmt = select(Transaction).where(Transaction.status.in_(["active", "split"]))
    if statement_id:
        stmt = stmt.where(Transaction.statement_id == statement_id)
    if account_id:
        stmt = stmt.where(Transaction.account_id == account_id)
    if date_from:
        stmt = stmt.where(Transaction.transaction_date >= date_from)
    if date_to:
        stmt = stmt.where(Transaction.transaction_date <= date_to)
    return list(session.scalars(stmt).all())


def _source_period(
    transactions: list[Transaction], date_from: date | None, date_to: date | None
) -> str:
    dates = [txn.transaction_date for txn in transactions if txn.transaction_date]
    start = date_from or (min(dates) if dates else None)
    end = date_to or (max(dates) if dates else None)
    if start and end:
        return f"{start.isoformat()} to {end.isoformat()}"
    if start:
        return f"from {start.isoformat()}"
    if end:
        return f"through {end.isoformat()}"
    return "all available local data"


def _recommendation(
    *,
    rule_id: str,
    priority: str,
    title: str,
    explanation: str,
    supporting_calculation: str,
    values: dict[str, str],
    source_period: str,
    suggested_action: str,
    disclaimer_category: str = "financial_observation",
) -> Recommendation:
    return Recommendation(
        rule_id=rule_id,
        priority=priority,
        title=title,
        explanation=explanation,
        supporting_calculation=supporting_calculation,
        values=values,
        source_period=source_period,
        suggested_action=suggested_action,
        disclaimer_category=disclaimer_category,
    )


def _expenses_greater_than_income(
    summary: AnalyticsSummary, source_period: str
) -> Recommendation | None:
    if summary.total_expenses <= summary.total_income or summary.total_expenses <= ZERO:
        return None
    difference = summary.total_expenses - summary.total_income
    return _recommendation(
        rule_id="expenses_greater_than_income",
        priority="high",
        title="Expenses are greater than income",
        explanation="Recorded expenses are higher than recorded income for this period.",
        supporting_calculation="total_expenses - total_income",
        values={
            "total_income": _money(summary.total_income),
            "total_expenses": _money(summary.total_expenses),
            "difference": _money(difference),
        },
        source_period=source_period,
        suggested_action=(
            "Review the largest categories and confirm income transactions are complete."
        ),
    )


def _declining_balance(
    transactions: list[Transaction], source_period: str
) -> Recommendation | None:
    balance_rows = sorted(
        [txn for txn in transactions if txn.running_balance is not None and txn.transaction_date],
        key=lambda txn: txn.transaction_date or date.min,
    )
    if len(balance_rows) < 2:
        return None
    first = balance_rows[0].running_balance or ZERO
    last = balance_rows[-1].running_balance or ZERO
    if last >= first:
        return None
    return _recommendation(
        rule_id="declining_closing_balance",
        priority="medium",
        title="Running balance declined",
        explanation="The last available running balance is lower than the first available balance.",
        supporting_calculation="last_running_balance - first_running_balance",
        values={
            "first_balance": _money(first),
            "last_balance": _money(last),
            "difference": _money(last - first),
        },
        source_period=source_period,
        suggested_action="Check whether the decline matches expected spending or transfers.",
    )


def _high_category_concentration(
    summary: AnalyticsSummary,
    thresholds: RecommendationThresholds,
    source_period: str,
) -> Recommendation | None:
    for category in summary.spending_by_category:
        if category.percentage >= thresholds.high_category_percent:
            return _recommendation(
                rule_id="high_category_concentration",
                priority="medium",
                title="One expense category dominates spending",
                explanation="A single category represents a large share of recorded expenses.",
                supporting_calculation="category_total / total_expenses * 100",
                values={
                    "category": category.category_name,
                    "category_total": _money(category.total),
                    "category_percent": _percent(category.percentage),
                    "threshold_percent": _percent(thresholds.high_category_percent),
                },
                source_period=source_period,
                suggested_action=(
                    "Review the category for expected large payments or miscategorized items."
                ),
            )
    return None


def _spending_increase(
    summary: AnalyticsSummary,
    thresholds: RecommendationThresholds,
    source_period: str,
) -> Recommendation | None:
    if len(summary.daily_spending) < 2:
        return None
    midpoint = len(summary.daily_spending) // 2
    first_half = sum((point.amount for point in summary.daily_spending[:midpoint]), ZERO)
    second_half = sum((point.amount for point in summary.daily_spending[midpoint:]), ZERO)
    increase = _ratio(second_half - first_half, first_half)
    if (
        first_half <= ZERO
        or second_half <= first_half
        or increase < thresholds.spending_increase_percent
    ):
        return None
    return _recommendation(
        rule_id="spending_increase_across_period",
        priority="medium",
        title="Spending increased within the period",
        explanation="Spending in the later part of the period is higher than the earlier part.",
        supporting_calculation=(
            "(second_half_spending - first_half_spending) / first_half_spending * 100"
        ),
        values={
            "first_half_spending": _money(first_half),
            "second_half_spending": _money(second_half),
            "increase_percent": _percent(increase),
            "threshold_percent": _percent(thresholds.spending_increase_percent),
        },
        source_period=source_period,
        suggested_action="Compare later-period purchases against normal recurring costs.",
    )


def _high_bank_fees(
    summary: AnalyticsSummary,
    thresholds: RecommendationThresholds,
    source_period: str,
) -> Recommendation | None:
    fee_percent = _ratio(summary.bank_fees, summary.total_expenses)
    if (
        summary.bank_fees < thresholds.high_bank_fee_amount
        and fee_percent < thresholds.high_bank_fee_percent
    ):
        return None
    return _recommendation(
        rule_id="high_bank_fees",
        priority="medium",
        title="Bank fees are notable",
        explanation=(
            "Fee-related categories are above the configured amount or expense-share threshold."
        ),
        supporting_calculation="bank_fees and bank_fees / total_expenses * 100",
        values={
            "bank_fees": _money(summary.bank_fees),
            "fee_percent": _percent(fee_percent),
            "amount_threshold": _money(thresholds.high_bank_fee_amount),
            "percent_threshold": _percent(thresholds.high_bank_fee_percent),
        },
        source_period=source_period,
        suggested_action=(
            "Review fee transactions and confirm whether cheaper account options exist."
        ),
    )


def _frequent_cash_withdrawals(
    transactions: list[Transaction],
    thresholds: RecommendationThresholds,
    source_period: str,
) -> Recommendation | None:
    withdrawals = [
        txn
        for txn in transactions
        if _is_expense(txn)
        and re.search(r"\b(atm|cajero|retiro|withdrawal)\b", txn.description, re.I)
    ]
    if len(withdrawals) < thresholds.cash_withdrawal_count:
        return None
    total = sum((abs(txn.amount) for txn in withdrawals), ZERO)
    return _recommendation(
        rule_id="frequent_cash_withdrawals",
        priority="low",
        title="Frequent cash withdrawals detected",
        explanation="Cash-withdrawal descriptions appear repeatedly in active transactions.",
        supporting_calculation="count(cash_withdrawal_transactions)",
        values={
            "withdrawal_count": str(len(withdrawals)),
            "withdrawal_total": _money(total),
            "threshold_count": str(thresholds.cash_withdrawal_count),
        },
        source_period=source_period,
        suggested_action="Confirm these withdrawals are expected and categorized consistently.",
    )


def _duplicate_charge_candidates(
    transactions: list[Transaction], source_period: str
) -> Recommendation | None:
    groups: dict[tuple[str, Decimal, date | None], list[Transaction]] = {}
    for txn in transactions:
        if not _is_expense(txn):
            continue
        key = (_normalize_description(txn.description), abs(txn.amount), txn.transaction_date)
        groups.setdefault(key, []).append(txn)
    duplicates = [rows for rows in groups.values() if len(rows) > 1]
    if not duplicates:
        return None
    first_group = duplicates[0]
    total = sum((abs(txn.amount) for txn in first_group), ZERO)
    return _recommendation(
        rule_id="duplicate_charge_candidates",
        priority="high",
        title="Possible duplicate charges",
        explanation=(
            "Two or more active expenses share the same normalized description, amount, and date."
        ),
        supporting_calculation="group by normalized_description, amount, transaction_date",
        values={
            "candidate_count": str(len(first_group)),
            "candidate_description": first_group[0].description,
            "candidate_total": _money(total),
        },
        source_period=source_period,
        suggested_action=(
            "Check the statement or merchant receipt before excluding or disputing anything."
        ),
        disclaimer_category="data_quality_warning",
    )


def _recurring_subscription_candidates(
    transactions: list[Transaction], source_period: str
) -> Recommendation | None:
    subscription_pattern = re.compile(
        r"(subscription|suscrip|netflix|spotify|apple|google|prime)", re.I
    )
    groups: dict[str, list[Transaction]] = {}
    for txn in transactions:
        if not _is_expense(txn) or not subscription_pattern.search(txn.description):
            continue
        groups.setdefault(_normalize_description(txn.description), []).append(txn)
    recurring = [
        rows
        for rows in groups.values()
        if len(rows) >= 2 and len({txn.transaction_date for txn in rows}) >= 2
    ]
    if not recurring:
        return None
    rows = sorted(recurring, key=len, reverse=True)[0]
    total = sum((abs(txn.amount) for txn in rows), ZERO)
    return _recommendation(
        rule_id="recurring_subscription_candidates",
        priority="low",
        title="Recurring subscription candidate",
        explanation="A subscription-like merchant appears on multiple dates.",
        supporting_calculation="count(subscription_keyword_transactions on distinct dates)",
        values={
            "merchant": rows[0].description,
            "transaction_count": str(len(rows)),
            "total": _money(total),
        },
        source_period=source_period,
        suggested_action="Confirm whether the subscription is still useful before changing it.",
    )


def _high_debt_payment_ratio(
    summary: AnalyticsSummary,
    transactions: list[Transaction],
    thresholds: RecommendationThresholds,
    source_period: str,
) -> Recommendation | None:
    debt_pattern = re.compile(r"(loan|credito|credit card|tarjeta|debt|cuota|prestamo)", re.I)
    debt_total = sum(
        (
            abs(txn.amount)
            for txn in transactions
            if _is_expense(txn) and debt_pattern.search(txn.description)
        ),
        ZERO,
    )
    debt_ratio = _ratio(debt_total, summary.total_income)
    if debt_ratio < thresholds.debt_ratio_percent:
        return None
    return _recommendation(
        rule_id="high_debt_payment_ratio",
        priority="medium",
        title="Debt-payment ratio is high",
        explanation="Debt-like payment descriptions represent a high share of recorded income.",
        supporting_calculation="debt_payment_total / total_income * 100",
        values={
            "debt_payment_total": _money(debt_total),
            "total_income": _money(summary.total_income),
            "debt_ratio_percent": _percent(debt_ratio),
            "threshold_percent": _percent(thresholds.debt_ratio_percent),
        },
        source_period=source_period,
        suggested_action=(
            "Review debt payments against your own budget before making financial decisions."
        ),
        disclaimer_category="not_financial_advice",
    )


def _many_uncategorized(
    summary: AnalyticsSummary,
    thresholds: RecommendationThresholds,
    source_period: str,
) -> Recommendation | None:
    uncategorized_percent = _ratio(
        Decimal(summary.uncategorized_count), Decimal(max(summary.transaction_count, 1))
    )
    if uncategorized_percent < thresholds.uncategorized_percent:
        return None
    return _recommendation(
        rule_id="many_uncategorized_transactions",
        priority="medium",
        title="Many transactions are uncategorized",
        explanation="A notable share of active transactions has no category.",
        supporting_calculation="uncategorized_count / transaction_count * 100",
        values={
            "uncategorized_count": str(summary.uncategorized_count),
            "transaction_count": str(summary.transaction_count),
            "uncategorized_percent": _percent(uncategorized_percent),
            "threshold_percent": _percent(thresholds.uncategorized_percent),
        },
        source_period=source_period,
        suggested_action="Categorize uncertain rows before relying on category charts.",
        disclaimer_category="data_quality_warning",
    )


def _unusual_merchant_frequency(
    summary: AnalyticsSummary,
    thresholds: RecommendationThresholds,
    source_period: str,
) -> Recommendation | None:
    if summary.expense_count <= 0 or not summary.top_merchants:
        return None
    merchant = summary.top_merchants[0]
    frequency = _ratio(Decimal(merchant.count), Decimal(summary.expense_count))
    if merchant.count < 3 or frequency < thresholds.unusual_merchant_percent:
        return None
    return _recommendation(
        rule_id="unusual_merchant_frequency",
        priority="low",
        title="One merchant appears frequently",
        explanation="One merchant accounts for a large share of expense transactions.",
        supporting_calculation="merchant_transaction_count / expense_transaction_count * 100",
        values={
            "merchant": merchant.name,
            "merchant_count": str(merchant.count),
            "expense_count": str(summary.expense_count),
            "frequency_percent": _percent(frequency),
            "threshold_percent": _percent(thresholds.unusual_merchant_percent),
        },
        source_period=source_period,
        suggested_action=(
            "Check whether these transactions are expected or should be grouped differently."
        ),
    )


def _low_data_quality(
    summary: AnalyticsSummary,
    thresholds: RecommendationThresholds,
    source_period: str,
) -> Recommendation | None:
    low_quality_percent = _ratio(
        Decimal(summary.low_confidence_count), Decimal(max(summary.transaction_count, 1))
    )
    if low_quality_percent < thresholds.low_quality_percent:
        return None
    return _recommendation(
        rule_id="low_data_quality",
        priority="high",
        title="Data quality may affect conclusions",
        explanation="A notable share of transactions has low categorization confidence.",
        supporting_calculation="low_confidence_count / transaction_count * 100",
        values={
            "low_confidence_count": str(summary.low_confidence_count),
            "transaction_count": str(summary.transaction_count),
            "low_quality_percent": _percent(low_quality_percent),
            "threshold_percent": _percent(thresholds.low_quality_percent),
        },
        source_period=source_period,
        suggested_action="Review low-confidence rows before using recommendations for decisions.",
        disclaimer_category="data_quality_warning",
    )


def _unreconciled_statements(
    session: Session,
    *,
    statement_id: str | None,
    account_id: str | None,
    source_period: str,
) -> Recommendation | None:
    stmt = select(ValidationResult).where(
        ValidationResult.severity.in_(["warning", "error"]),
        ValidationResult.status != "passed",
    )
    if statement_id:
        stmt = stmt.where(ValidationResult.statement_id == statement_id)
    elif account_id:
        stmt = stmt.where(ValidationResult.statement.has(account_id=account_id))
    issue = session.scalars(stmt.limit(1)).first()
    if issue is None:
        return None
    return _recommendation(
        rule_id="unreconciled_statements",
        priority="high",
        title="Statement reconciliation has open issues",
        explanation="Saved validation results include a warning or error for this data set.",
        supporting_calculation=(
            "exists(validation_result where severity in warning,error and status != passed)"
        ),
        values={
            "check_name": issue.check_name,
            "severity": issue.severity,
            "message": issue.message,
        },
        source_period=source_period,
        suggested_action="Resolve reconciliation issues before treating analytics as final.",
        disclaimer_category="data_quality_warning",
    )
