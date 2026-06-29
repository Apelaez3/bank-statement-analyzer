"""Tests for the financial analytics engine — Sprint 8."""

from __future__ import annotations

from collections.abc import Generator
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from bank_analyzer_backend.analytics import compute_analytics
from bank_analyzer_backend.config import get_settings
from bank_analyzer_backend.database import Base, create_database_engine, get_db_session
from bank_analyzer_backend.main import create_app
from bank_analyzer_backend.models import (
    Account,
    Category,
    Statement,
    Transaction,
    TransactionSplit,
    User,
)


@pytest.fixture
def analytics_session() -> Generator[Session, None, None]:
    """In-memory session for analytics unit tests."""
    engine = create_database_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with factory() as session:
        yield session


@pytest.fixture
def analytics_client(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Generator[TestClient, None, None]:
    """Test client with seeded transactions for analytics tests."""
    get_settings.cache_clear()
    monkeypatch.setenv("BANK_ANALYZER_UPLOAD_DIR", str(tmp_path / "uploads"))
    engine = create_database_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    app = create_app()

    with session_factory() as session:
        user = User(display_name="Test User")
        session.add(user)
        session.flush()
        account = Account(user_id=user.id, institution_name="Test Bank")
        session.add(account)
        session.flush()
        statement = Statement(account_id=account.id, status="parsed")
        session.add(statement)
        session.flush()

        groceries = Category(name="Groceries", kind="expense")
        salary = Category(name="Salary", kind="income")
        fees = Category(name="Fees & Charges", kind="expense")
        session.add_all([groceries, salary, fees])
        session.flush()

        # Income transactions (credits)
        session.add(
            Transaction(
                account_id=account.id,
                statement_id=statement.id,
                description="NOMINA PAGO",
                amount=Decimal("5000000.00"),
                credit_amount=Decimal("5000000.00"),
                transaction_date=date(2026, 6, 1),
                category_id=salary.id,
                status="active",
            )
        )
        session.add(
            Transaction(
                account_id=account.id,
                statement_id=statement.id,
                description="FREELANCE PAYMENT",
                amount=Decimal("1000000.00"),
                credit_amount=Decimal("1000000.00"),
                transaction_date=date(2026, 6, 15),
                status="active",
            )
        )

        # Expense transactions (debits)
        session.add(
            Transaction(
                account_id=account.id,
                statement_id=statement.id,
                description="SUPERMERCADO EXITO",
                amount=Decimal("-150000.00"),
                debit_amount=Decimal("150000.00"),
                transaction_date=date(2026, 6, 5),
                category_id=groceries.id,
                status="active",
            )
        )
        session.add(
            Transaction(
                account_id=account.id,
                statement_id=statement.id,
                description="CUOTA DE MANEJO",
                amount=Decimal("-25000.00"),
                debit_amount=Decimal("25000.00"),
                transaction_date=date(2026, 6, 10),
                category_id=fees.id,
                status="active",
            )
        )
        session.add(
            Transaction(
                account_id=account.id,
                statement_id=statement.id,
                description="RESTAURANTE",
                amount=Decimal("-80000.00"),
                debit_amount=Decimal("80000.00"),
                transaction_date=date(2026, 6, 12),
                status="active",
            )
        )

        # Excluded transaction (should be omitted)
        session.add(
            Transaction(
                account_id=account.id,
                statement_id=statement.id,
                description="EXCLUDED TXN",
                amount=Decimal("-999999.00"),
                debit_amount=Decimal("999999.00"),
                transaction_date=date(2026, 6, 20),
                status="excluded",
            )
        )

        session.commit()

    def override_session() -> Generator[Session, None, None]:
        with session_factory() as session:
            yield session

    app.dependency_overrides[get_db_session] = override_session
    with TestClient(app) as client:
        yield client
    get_settings.cache_clear()


def _seed_basic(session: Session) -> tuple[Account, Statement, Category, Category]:
    user = User(display_name="Test")
    session.add(user)
    session.flush()
    account = Account(user_id=user.id, institution_name="Bank")
    session.add(account)
    session.flush()
    stmt = Statement(account_id=account.id, status="parsed")
    session.add(stmt)
    session.flush()
    expense_cat = Category(name="Groceries", kind="expense")
    income_cat = Category(name="Salary", kind="income")
    session.add_all([expense_cat, income_cat])
    session.flush()
    return account, stmt, expense_cat, income_cat


class TestAnalyticsEngine:
    """Test the core analytics computation."""

    def test_empty_transactions(self, analytics_session: Session) -> None:
        result = compute_analytics(analytics_session)
        assert result.transaction_count == 0
        assert result.total_income == Decimal("0.00")
        assert result.total_expenses == Decimal("0.00")
        assert result.savings_rate == Decimal("0.00")

    def test_basic_income_and_expenses(self, analytics_session: Session) -> None:
        account, stmt, expense_cat, income_cat = _seed_basic(analytics_session)

        analytics_session.add(
            Transaction(
                account_id=account.id,
                statement_id=stmt.id,
                description="SALARY",
                amount=Decimal("3000000.00"),
                credit_amount=Decimal("3000000.00"),
                transaction_date=date(2026, 6, 1),
                category_id=income_cat.id,
                status="active",
            )
        )
        analytics_session.add(
            Transaction(
                account_id=account.id,
                statement_id=stmt.id,
                description="GROCERIES",
                amount=Decimal("-500000.00"),
                debit_amount=Decimal("500000.00"),
                transaction_date=date(2026, 6, 10),
                category_id=expense_cat.id,
                status="active",
            )
        )
        analytics_session.flush()

        result = compute_analytics(analytics_session)
        assert result.transaction_count == 2
        assert result.total_income == Decimal("3000000.00")
        assert result.total_expenses == Decimal("500000.00")
        assert result.net_cash_flow == Decimal("2500000.00")
        assert result.savings_rate > Decimal("80")
        assert result.income_count == 1
        assert result.expense_count == 1

    def test_excluded_transactions_omitted(self, analytics_session: Session) -> None:
        account, stmt, expense_cat, _income_cat = _seed_basic(analytics_session)

        analytics_session.add(
            Transaction(
                account_id=account.id,
                statement_id=stmt.id,
                description="ACTIVE",
                amount=Decimal("-100000.00"),
                debit_amount=Decimal("100000.00"),
                transaction_date=date(2026, 6, 5),
                category_id=expense_cat.id,
                status="active",
            )
        )
        analytics_session.add(
            Transaction(
                account_id=account.id,
                statement_id=stmt.id,
                description="EXCLUDED",
                amount=Decimal("-999999.00"),
                debit_amount=Decimal("999999.00"),
                transaction_date=date(2026, 6, 6),
                status="excluded",
            )
        )
        analytics_session.flush()

        result = compute_analytics(analytics_session)
        assert result.transaction_count == 1
        assert result.total_expenses == Decimal("100000.00")

    def test_split_transactions(self, analytics_session: Session) -> None:
        account, stmt, expense_cat, income_cat = _seed_basic(analytics_session)

        txn = Transaction(
            account_id=account.id,
            statement_id=stmt.id,
            description="MIXED PURCHASE",
            amount=Decimal("-200000.00"),
            debit_amount=Decimal("200000.00"),
            transaction_date=date(2026, 6, 5),
            status="split",
        )
        analytics_session.add(txn)
        analytics_session.flush()

        # Split into two categories
        analytics_session.add(
            TransactionSplit(
                transaction_id=txn.id,
                category_id=expense_cat.id,
                amount=Decimal("150000.00"),
            )
        )
        analytics_session.add(
            TransactionSplit(
                transaction_id=txn.id,
                category_id=income_cat.id,
                amount=Decimal("50000.00"),
            )
        )
        analytics_session.flush()

        result = compute_analytics(analytics_session)
        assert result.transaction_count == 1
        assert result.total_expenses == Decimal("200000.00")
        # Category breakdown should have both split categories
        assert len(result.spending_by_category) == 2

    def test_zero_income_no_division_error(self, analytics_session: Session) -> None:
        account, stmt, expense_cat, _income_cat = _seed_basic(analytics_session)

        analytics_session.add(
            Transaction(
                account_id=account.id,
                statement_id=stmt.id,
                description="EXPENSE ONLY",
                amount=Decimal("-50000.00"),
                debit_amount=Decimal("50000.00"),
                transaction_date=date(2026, 6, 1),
                category_id=expense_cat.id,
                status="active",
            )
        )
        analytics_session.flush()

        result = compute_analytics(analytics_session)
        assert result.savings_rate == Decimal("0.00")
        assert result.total_expenses == Decimal("50000.00")

    def test_date_filter(self, analytics_session: Session) -> None:
        account, stmt, expense_cat, _income_cat = _seed_basic(analytics_session)

        analytics_session.add(
            Transaction(
                account_id=account.id,
                statement_id=stmt.id,
                description="JUNE 1",
                amount=Decimal("-10000.00"),
                debit_amount=Decimal("10000.00"),
                transaction_date=date(2026, 6, 1),
                category_id=expense_cat.id,
                status="active",
            )
        )
        analytics_session.add(
            Transaction(
                account_id=account.id,
                statement_id=stmt.id,
                description="JUNE 20",
                amount=Decimal("-20000.00"),
                debit_amount=Decimal("20000.00"),
                transaction_date=date(2026, 6, 20),
                category_id=expense_cat.id,
                status="active",
            )
        )
        analytics_session.flush()

        result = compute_analytics(
            analytics_session,
            date_from=date(2026, 6, 15),
            date_to=date(2026, 6, 30),
        )
        assert result.transaction_count == 1
        assert result.total_expenses == Decimal("20000.00")

    def test_category_breakdown_percentages(self, analytics_session: Session) -> None:
        account, stmt, expense_cat, _income_cat = _seed_basic(analytics_session)
        dining = Category(name="Dining", kind="expense")
        analytics_session.add(dining)
        analytics_session.flush()

        analytics_session.add(
            Transaction(
                account_id=account.id,
                statement_id=stmt.id,
                description="GROCERIES",
                amount=Decimal("-75000.00"),
                debit_amount=Decimal("75000.00"),
                transaction_date=date(2026, 6, 1),
                category_id=expense_cat.id,
                status="active",
            )
        )
        analytics_session.add(
            Transaction(
                account_id=account.id,
                statement_id=stmt.id,
                description="RESTAURANT",
                amount=Decimal("-25000.00"),
                debit_amount=Decimal("25000.00"),
                transaction_date=date(2026, 6, 2),
                category_id=dining.id,
                status="active",
            )
        )
        analytics_session.flush()

        result = compute_analytics(analytics_session)
        assert len(result.spending_by_category) == 2
        groceries_cat = next(
            c for c in result.spending_by_category if c.category_name == "Groceries"
        )
        assert groceries_cat.percentage == Decimal("75.00")
        dining_cat = next(
            c for c in result.spending_by_category if c.category_name == "Dining"
        )
        assert dining_cat.percentage == Decimal("25.00")


class TestAnalyticsAPI:
    """Test the analytics API endpoint."""

    def test_get_analytics(self, analytics_client: TestClient) -> None:
        resp = analytics_client.get("/analytics")
        assert resp.status_code == 200
        data = resp.json()

        assert data["transaction_count"] == 5
        assert Decimal(data["total_income"]) == Decimal("6000000.00")
        assert Decimal(data["total_expenses"]) == Decimal("255000.00")
        assert Decimal(data["net_cash_flow"]) == Decimal("5745000.00")
        assert Decimal(data["bank_fees"]) == Decimal("25000.00")
        assert data["income_count"] == 2
        assert data["expense_count"] == 3

    def test_excluded_not_counted(self, analytics_client: TestClient) -> None:
        resp = analytics_client.get("/analytics")
        data = resp.json()
        # The excluded transaction of 999999 should NOT be in expenses
        assert Decimal(data["total_expenses"]) < Decimal("999999.00")

    def test_category_breakdown_in_response(self, analytics_client: TestClient) -> None:
        resp = analytics_client.get("/analytics")
        data = resp.json()
        assert len(data["spending_by_category"]) > 0
        assert len(data["income_by_category"]) > 0

    def test_daily_series_in_response(self, analytics_client: TestClient) -> None:
        resp = analytics_client.get("/analytics")
        data = resp.json()
        assert len(data["daily_spending"]) > 0
        assert all("date" in d and "amount" in d for d in data["daily_spending"])

    def test_top_merchants(self, analytics_client: TestClient) -> None:
        resp = analytics_client.get("/analytics")
        data = resp.json()
        assert len(data["top_merchants"]) > 0
        assert data["top_merchants"][0]["count"] >= 1

    def test_filter_by_date(self, analytics_client: TestClient) -> None:
        resp = analytics_client.get(
            "/analytics", params={"date_from": "2026-06-10", "date_to": "2026-06-15"}
        )
        assert resp.status_code == 200
        data = resp.json()
        # Only transactions from June 10-15 should be included
        assert data["transaction_count"] < 5
