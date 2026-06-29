"""Tests for the review and correction workflow — Sprint 7."""

from __future__ import annotations

from collections.abc import Generator
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from bank_analyzer_backend.config import get_settings
from bank_analyzer_backend.database import Base, create_database_engine, get_db_session
from bank_analyzer_backend.main import create_app
from bank_analyzer_backend.models import (
    Account,
    Category,
    Statement,
    Transaction,
    User,
)


@pytest.fixture
def review_client(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Generator[TestClient, None, None]:
    """Test client with seeded transactions for review tests."""
    get_settings.cache_clear()
    monkeypatch.setenv("BANK_ANALYZER_UPLOAD_DIR", str(tmp_path / "uploads"))
    engine = create_database_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    app = create_app()

    # Seed test data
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
        cat = Category(name="Groceries", kind="expense")
        session.add(cat)
        session.flush()

        # Add test transactions
        for i in range(5):
            txn = Transaction(
                account_id=account.id,
                statement_id=statement.id,
                description=f"Transaction {i} SUPERMERCADO",
                amount=Decimal(f"{(i + 1) * 10000}.00"),
                transaction_date=date(2026, 6, 10 + i),
                status="active",
            )
            session.add(txn)
        session.commit()

    def override_session() -> Generator[Session, None, None]:
        with session_factory() as session:
            yield session

    app.dependency_overrides[get_db_session] = override_session
    with TestClient(app) as client:
        yield client
    get_settings.cache_clear()


class TestTransactionList:
    """Test transaction listing with filters and pagination."""

    def test_list_all_transactions(self, review_client: TestClient) -> None:
        resp = review_client.get("/transactions")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 5
        assert len(data["transactions"]) == 5
        assert data["page"] == 1

    def test_search_filter(self, review_client: TestClient) -> None:
        resp = review_client.get("/transactions", params={"search": "SUPERMERCADO"})
        assert resp.status_code == 200
        assert resp.json()["total"] == 5

        resp = review_client.get("/transactions", params={"search": "NONEXISTENT"})
        assert resp.json()["total"] == 0

    def test_pagination(self, review_client: TestClient) -> None:
        resp = review_client.get("/transactions", params={"page_size": 2, "page": 1})
        data = resp.json()
        assert len(data["transactions"]) == 2
        assert data["total_pages"] == 3

        resp = review_client.get("/transactions", params={"page_size": 2, "page": 3})
        data = resp.json()
        assert len(data["transactions"]) == 1

    def test_sort_by_amount(self, review_client: TestClient) -> None:
        resp = review_client.get(
            "/transactions", params={"sort_by": "amount", "sort_order": "asc"}
        )
        amounts = [t["amount"] for t in resp.json()["transactions"]]
        assert amounts == sorted(amounts, key=lambda x: float(x))


class TestTransactionEdit:
    """Test inline editing with audit trail."""

    def test_edit_description(self, review_client: TestClient) -> None:
        resp = review_client.get("/transactions")
        txn_id = resp.json()["transactions"][0]["id"]

        resp = review_client.patch(
            f"/transactions/{txn_id}",
            json={"description": "EDITED DESCRIPTION"},
        )
        assert resp.status_code == 200
        assert resp.json()["description"] == "EDITED DESCRIPTION"
        assert resp.json()["user_confirmed"] is True

    def test_edit_category(self, review_client: TestClient) -> None:
        # Get category
        cat_resp = review_client.get("/categories")
        cats = cat_resp.json()
        if not cats:
            cat_resp = review_client.post(
                "/categories", json={"name": "TestCat", "kind": "expense"}
            )
            cat_id = cat_resp.json()["id"]
        else:
            cat_id = cats[0]["id"]

        resp = review_client.get("/transactions")
        txn_id = resp.json()["transactions"][0]["id"]

        resp = review_client.patch(
            f"/transactions/{txn_id}",
            json={"category_id": cat_id},
        )
        assert resp.status_code == 200
        assert resp.json()["category_id"] == cat_id
        assert resp.json()["categorization_source"] == "user_correction"

    def test_edit_creates_audit_trail(self, review_client: TestClient) -> None:
        resp = review_client.get("/transactions")
        txn_id = resp.json()["transactions"][0]["id"]

        review_client.patch(
            f"/transactions/{txn_id}",
            json={"description": "CORRECTION 1"},
        )
        review_client.patch(
            f"/transactions/{txn_id}",
            json={"description": "CORRECTION 2"},
        )

        resp = review_client.get(f"/transactions/{txn_id}/corrections")
        assert resp.status_code == 200
        corrections = resp.json()
        assert len(corrections) >= 2

    def test_edit_nonexistent_returns_404(self, review_client: TestClient) -> None:
        resp = review_client.patch(
            "/transactions/nonexistent-id",
            json={"description": "test"},
        )
        assert resp.status_code == 404


class TestTransactionSplit:
    """Test transaction split workflow."""

    def test_split_transaction(self, review_client: TestClient) -> None:
        # Create categories
        cat1 = review_client.post(
            "/categories", json={"name": "Split1", "kind": "expense"}
        ).json()["id"]
        cat2 = review_client.post(
            "/categories", json={"name": "Split2", "kind": "expense"}
        ).json()["id"]

        # Get a transaction
        resp = review_client.get("/transactions")
        txn = resp.json()["transactions"][0]
        txn_id = txn["id"]
        amount = Decimal(txn["amount"])
        half = amount / 2

        resp = review_client.post(
            f"/transactions/{txn_id}/split",
            json={
                "splits": [
                    {"category_id": cat1, "amount": str(half), "note": "First half"},
                    {
                        "category_id": cat2,
                        "amount": str(amount - half),
                        "note": "Second half",
                    },
                ]
            },
        )
        assert resp.status_code == 200
        splits = resp.json()
        assert len(splits) == 2

        # Verify transaction status updated
        txn_resp = review_client.get(f"/transactions/{txn_id}")
        assert txn_resp.json()["status"] == "split"

    def test_split_amount_mismatch_rejected(self, review_client: TestClient) -> None:
        cat = review_client.post(
            "/categories", json={"name": "SplitBad", "kind": "expense"}
        ).json()["id"]

        resp = review_client.get("/transactions")
        txn = resp.json()["transactions"][0]
        txn_id = txn["id"]

        resp = review_client.post(
            f"/transactions/{txn_id}/split",
            json={"splits": [{"category_id": cat, "amount": "1.00"}]},
        )
        assert resp.status_code == 422


class TestBulkActions:
    """Test bulk exclude/include/confirm."""

    def test_bulk_exclude_and_include(self, review_client: TestClient) -> None:
        resp = review_client.get("/transactions")
        ids = [t["id"] for t in resp.json()["transactions"][:2]]

        resp = review_client.post(
            "/transactions/bulk/exclude",
            json={"transaction_ids": ids},
        )
        assert resp.status_code == 200
        assert resp.json()["updated_count"] == 2

        # Verify excluded
        resp = review_client.get("/transactions", params={"status": "excluded"})
        assert resp.json()["total"] == 2

        # Re-include
        resp = review_client.post(
            "/transactions/bulk/include",
            json={"transaction_ids": ids},
        )
        assert resp.json()["updated_count"] == 2

    def test_bulk_confirm(self, review_client: TestClient) -> None:
        resp = review_client.get("/transactions")
        ids = [t["id"] for t in resp.json()["transactions"][:3]]

        resp = review_client.post(
            "/transactions/bulk/confirm",
            json={"transaction_ids": ids},
        )
        assert resp.status_code == 200
        assert resp.json()["updated_count"] == 3

        # Verify confirmed
        resp = review_client.get("/transactions", params={"user_confirmed": "true"})
        assert resp.json()["total"] >= 3


class TestUserConfirmedProtection:
    """Test that confirmed edits survive re-categorization."""

    def test_confirmed_transaction_protected(self, review_client: TestClient) -> None:
        # Get a transaction and confirm it with a category
        cat_resp = review_client.post(
            "/categories", json={"name": "Protected", "kind": "expense"}
        )
        cat_id = cat_resp.json()["id"]

        resp = review_client.get("/transactions")
        txn_id = resp.json()["transactions"][0]["id"]

        # Edit and confirm
        review_client.patch(
            f"/transactions/{txn_id}",
            json={"category_id": cat_id, "user_confirmed": True},
        )

        # Verify it persists
        resp = review_client.get(f"/transactions/{txn_id}")
        assert resp.json()["user_confirmed"] is True
        assert resp.json()["category_id"] == cat_id
