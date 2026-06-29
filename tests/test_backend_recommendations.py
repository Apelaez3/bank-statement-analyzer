"""Tests for deterministic recommendation rules — Sprint 10."""

from __future__ import annotations

from collections.abc import Generator
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from bank_analyzer_backend.config import Settings, get_settings
from bank_analyzer_backend.database import Base, create_database_engine, get_db_session
from bank_analyzer_backend.main import create_app
from bank_analyzer_backend.models import (
    Account,
    Category,
    Statement,
    Transaction,
    User,
    ValidationResult,
)
from bank_analyzer_backend.recommendations import (
    RecommendationThresholds,
    generate_recommendations,
)


@pytest.fixture
def recommendation_session() -> Generator[Session, None, None]:
    engine = create_database_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with factory() as session:
        yield session


def _thresholds() -> RecommendationThresholds:
    return RecommendationThresholds(
        high_category_percent=Decimal("20"),
        spending_increase_percent=Decimal("10"),
        high_bank_fee_percent=Decimal("1"),
        high_bank_fee_amount=Decimal("1"),
        cash_withdrawal_count=2,
        debt_ratio_percent=Decimal("10"),
        uncategorized_percent=Decimal("10"),
        unusual_merchant_percent=Decimal("20"),
        low_quality_percent=Decimal("10"),
    )


def _add_txn(
    session: Session,
    account: Account,
    statement: Statement,
    *,
    description: str,
    amount: str,
    txn_date: date,
    category: Category | None = None,
    confidence: str | None = "0.95",
    status: str = "active",
    running_balance: str | None = None,
) -> None:
    decimal_amount = Decimal(amount)
    session.add(
        Transaction(
            account_id=account.id,
            statement_id=statement.id,
            description=description,
            amount=decimal_amount,
            debit_amount=abs(decimal_amount) if decimal_amount < 0 else None,
            credit_amount=decimal_amount if decimal_amount > 0 else None,
            transaction_date=txn_date,
            category_id=category.id if category else None,
            categorization_confidence=Decimal(confidence) if confidence else None,
            status=status,
            running_balance=Decimal(running_balance) if running_balance else None,
        )
    )


def _seed_recommendation_data(session: Session) -> tuple[Account, Statement]:
    user = User(display_name="Local Test")
    session.add(user)
    session.flush()
    account = Account(user_id=user.id, institution_name="Synthetic Bank")
    session.add(account)
    session.flush()
    statement = Statement(account_id=account.id, status="parsed")
    session.add(statement)
    session.flush()

    salary = Category(name="Salary", kind="income")
    groceries = Category(name="Groceries", kind="expense")
    fees = Category(name="Fees & Charges", kind="expense")
    session.add_all([salary, groceries, fees])
    session.flush()

    _add_txn(
        session,
        account,
        statement,
        description="NOMINA",
        amount="1000.00",
        txn_date=date(2026, 6, 1),
        category=salary,
        running_balance="1500.00",
    )
    _add_txn(
        session,
        account,
        statement,
        description="SUPERMERCADO UNO",
        amount="-100.00",
        txn_date=date(2026, 6, 2),
        category=groceries,
        running_balance="1400.00",
        confidence="0.50",
    )
    _add_txn(
        session,
        account,
        statement,
        description="SUPERMERCADO UNO",
        amount="-120.00",
        txn_date=date(2026, 6, 3),
        category=groceries,
        running_balance="1280.00",
    )
    _add_txn(
        session,
        account,
        statement,
        description="SUPERMERCADO UNO",
        amount="-700.00",
        txn_date=date(2026, 6, 20),
        category=groceries,
        running_balance="580.00",
    )
    _add_txn(
        session,
        account,
        statement,
        description="CUOTA DE MANEJO",
        amount="-60.00",
        txn_date=date(2026, 6, 21),
        category=fees,
        confidence="0.50",
    )
    _add_txn(
        session,
        account,
        statement,
        description="PAGO TARJETA CREDITO",
        amount="-400.00",
        txn_date=date(2026, 6, 22),
    )
    _add_txn(
        session,
        account,
        statement,
        description="CAJERO RETIRO",
        amount="-20.00",
        txn_date=date(2026, 6, 23),
    )
    _add_txn(
        session,
        account,
        statement,
        description="CAJERO RETIRO",
        amount="-20.00",
        txn_date=date(2026, 6, 24),
    )
    _add_txn(
        session,
        account,
        statement,
        description="DUP MERCHANT",
        amount="-33.00",
        txn_date=date(2026, 6, 25),
    )
    _add_txn(
        session,
        account,
        statement,
        description="DUP MERCHANT",
        amount="-33.00",
        txn_date=date(2026, 6, 25),
    )
    _add_txn(
        session,
        account,
        statement,
        description="NETFLIX",
        amount="-20.00",
        txn_date=date(2026, 6, 5),
    )
    _add_txn(
        session,
        account,
        statement,
        description="NETFLIX",
        amount="-20.00",
        txn_date=date(2026, 6, 28),
    )
    _add_txn(
        session,
        account,
        statement,
        description="LATE LARGE PURCHASE",
        amount="-900.00",
        txn_date=date(2026, 6, 29),
        category=groceries,
    )
    _add_txn(
        session,
        account,
        statement,
        description="EXCLUDED DUP MERCHANT",
        amount="-9999.00",
        txn_date=date(2026, 6, 25),
        status="excluded",
    )
    session.add(
        ValidationResult(
            statement_id=statement.id,
            check_name="balance_check",
            severity="error",
            status="failed",
            message="Synthetic reconciliation mismatch.",
        )
    )
    session.flush()
    return account, statement


class TestRecommendationEngine:
    def test_generates_traceable_recommendations_for_every_rule(
        self, recommendation_session: Session
    ) -> None:
        _account, statement = _seed_recommendation_data(recommendation_session)

        recommendations = generate_recommendations(
            recommendation_session,
            Settings(),
            statement_id=statement.id,
            thresholds=_thresholds(),
        )
        by_rule = {rec.rule_id: rec for rec in recommendations}

        assert set(by_rule) == {
            "declining_closing_balance",
            "duplicate_charge_candidates",
            "expenses_greater_than_income",
            "frequent_cash_withdrawals",
            "high_bank_fees",
            "high_category_concentration",
            "high_debt_payment_ratio",
            "low_data_quality",
            "many_uncategorized_transactions",
            "recurring_subscription_candidates",
            "spending_increase_across_period",
            "unreconciled_statements",
            "unusual_merchant_frequency",
        }
        for recommendation in recommendations:
            assert recommendation.priority in {"high", "medium", "low"}
            assert recommendation.supporting_calculation
            assert recommendation.values
            assert recommendation.source_period == "2026-06-01 to 2026-06-29"
            assert recommendation.suggested_action
            assert recommendation.disclaimer_category

        all_values = " ".join(
            value for rec in recommendations for value in rec.values.values()
        )
        assert "9999.00" not in all_values

    def test_no_recommendations_for_empty_data(
        self, recommendation_session: Session
    ) -> None:
        recommendations = generate_recommendations(
            recommendation_session,
            Settings(),
            thresholds=_thresholds(),
        )
        assert recommendations == []


def test_recommendations_api(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    get_settings.cache_clear()
    monkeypatch.setenv("BANK_ANALYZER_UPLOAD_DIR", str(tmp_path / "uploads"))
    monkeypatch.setenv("BANK_ANALYZER_RECOMMENDATION_HIGH_CATEGORY_PERCENT", "20")
    monkeypatch.setenv("BANK_ANALYZER_RECOMMENDATION_SPENDING_INCREASE_PERCENT", "10")
    monkeypatch.setenv("BANK_ANALYZER_RECOMMENDATION_HIGH_BANK_FEE_AMOUNT", "1")
    monkeypatch.setenv("BANK_ANALYZER_RECOMMENDATION_CASH_WITHDRAWAL_COUNT", "2")
    monkeypatch.setenv("BANK_ANALYZER_RECOMMENDATION_DEBT_RATIO_PERCENT", "10")
    monkeypatch.setenv("BANK_ANALYZER_RECOMMENDATION_UNCATEGORIZED_PERCENT", "10")
    monkeypatch.setenv("BANK_ANALYZER_RECOMMENDATION_UNUSUAL_MERCHANT_PERCENT", "20")
    monkeypatch.setenv("BANK_ANALYZER_RECOMMENDATION_LOW_QUALITY_PERCENT", "10")

    engine = create_database_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with session_factory() as session:
        _account, statement = _seed_recommendation_data(session)
        statement_id = statement.id
        session.commit()

    app = create_app()

    def override_session() -> Generator[Session, None, None]:
        with session_factory() as session:
            yield session

    app.dependency_overrides[get_db_session] = override_session
    with TestClient(app) as client:
        response = client.get("/recommendations", params={"statement_id": statement_id})

    assert response.status_code == 200
    data = response.json()
    assert {item["rule_id"] for item in data} >= {
        "expenses_greater_than_income",
        "duplicate_charge_candidates",
        "unreconciled_statements",
    }
    assert all("supporting_calculation" in item for item in data)
    get_settings.cache_clear()
