"""Tests for the categorization engine — rule precedence, CRUD, and preview."""

from __future__ import annotations

from collections.abc import Generator
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from bank_analyzer_backend.categorization import (
    categorize_transaction,
    categorize_transactions,
)
from bank_analyzer_backend.config import get_settings
from bank_analyzer_backend.database import Base, create_database_engine, get_db_session
from bank_analyzer_backend.default_categories import (
    seed_default_categories,
    seed_default_rules,
)
from bank_analyzer_backend.main import create_app
from bank_analyzer_backend.models import (
    Account,
    CategorizationRule,
    Category,
    Statement,
    Transaction,
    User,
)


@pytest.fixture
def cat_session() -> Generator[Session, None, None]:
    """In-memory database session for unit tests."""
    engine = create_database_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with factory() as session:
        yield session


@pytest.fixture
def cat_client(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Generator[TestClient, None, None]:
    """Test client for categorization API endpoints."""
    get_settings.cache_clear()
    monkeypatch.setenv("BANK_ANALYZER_UPLOAD_DIR", str(tmp_path / "uploads"))
    engine = create_database_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    app = create_app()

    def override_session() -> Generator[Session, None, None]:
        with session_factory() as session:
            yield session

    app.dependency_overrides[get_db_session] = override_session
    with TestClient(app) as client:
        yield client
    get_settings.cache_clear()


def _create_test_data(session: Session) -> tuple[User, Account, Statement]:
    """Create minimal test data for categorization tests."""
    user = User(display_name="Test User")
    session.add(user)
    session.flush()
    account = Account(user_id=user.id, institution_name="Test Bank")
    session.add(account)
    session.flush()
    statement = Statement(account_id=account.id, status="parsed")
    session.add(statement)
    session.flush()
    return user, account, statement


def _create_transaction(
    session: Session,
    account: Account,
    statement: Statement,
    description: str,
    amount: Decimal = Decimal("50000.00"),
    *,
    user_confirmed: bool = False,
    category_id: str | None = None,
) -> Transaction:
    txn = Transaction(
        account_id=account.id,
        statement_id=statement.id,
        description=description,
        amount=amount,
        user_confirmed=user_confirmed,
        category_id=category_id,
    )
    session.add(txn)
    session.flush()
    return txn


# ─── Unit Tests: Rule Matching ──────────────────────────────────────────────


class TestRulePrecedence:
    """Test that categorization follows the defined precedence order."""

    def test_user_confirmed_not_overwritten(self, cat_session: Session) -> None:
        """User-confirmed transactions are never overwritten."""
        _user, account, statement = _create_test_data(cat_session)
        cat = Category(name="Salary", kind="income")
        cat_session.add(cat)
        cat_session.flush()

        txn = _create_transaction(
            cat_session,
            account,
            statement,
            "NOMINA PAGO",
            user_confirmed=True,
            category_id=cat.id,
        )
        # Load the relationship
        cat_session.refresh(txn)

        result = categorize_transaction(txn, [], {}, {})
        assert result.source == "user_correction"
        assert result.category_id == cat.id
        assert result.confidence == Decimal("1.0000")

    def test_keyword_rule_matches(self, cat_session: Session) -> None:
        """A keyword rule matches when the pattern appears in the description."""
        _user, account, statement = _create_test_data(cat_session)
        cat = Category(name="Groceries", kind="expense")
        cat_session.add(cat)
        cat_session.flush()

        rule = CategorizationRule(
            category_id=cat.id,
            name="Supermarket keyword",
            rule_type="keyword",
            pattern="supermercado",
            priority=100,
            enabled=True,
        )
        cat_session.add(rule)
        cat_session.flush()
        cat_session.refresh(rule)

        txn = _create_transaction(
            cat_session, account, statement, "COMPRA SUPERMERCADO EXITO"
        )

        result = categorize_transaction(txn, [rule], {}, {})
        assert result.source == "rule"
        assert result.category_id == cat.id
        assert result.rule_id == rule.id
        assert result.confidence == Decimal("0.9000")

    def test_exact_rule_matches(self, cat_session: Session) -> None:
        """An exact rule matches only when description equals the pattern."""
        _user, account, statement = _create_test_data(cat_session)
        cat = Category(name="Fees & Charges", kind="expense")
        cat_session.add(cat)
        cat_session.flush()

        rule = CategorizationRule(
            category_id=cat.id,
            name="Exact cuota",
            rule_type="exact",
            pattern="cuota de manejo",
            priority=50,
            enabled=True,
        )
        cat_session.add(rule)
        cat_session.flush()
        cat_session.refresh(rule)

        # Exact match
        txn1 = _create_transaction(cat_session, account, statement, "Cuota de Manejo")
        result1 = categorize_transaction(txn1, [rule], {}, {})
        assert result1.source == "rule"

        # Non-exact (extra text)
        txn2 = _create_transaction(
            cat_session, account, statement, "Cuota de Manejo Tarjeta"
        )
        result2 = categorize_transaction(txn2, [rule], {}, {})
        assert result2.source == "uncategorized"

    def test_regex_rule_matches(self, cat_session: Session) -> None:
        """A regex rule matches using the pattern as a regular expression."""
        _user, account, statement = _create_test_data(cat_session)
        cat = Category(name="Transportation", kind="expense")
        cat_session.add(cat)
        cat_session.flush()

        rule = CategorizationRule(
            category_id=cat.id,
            name="Uber regex",
            rule_type="regex",
            pattern=r"uber\s*(trip|eats)?",
            priority=100,
            enabled=True,
        )
        cat_session.add(rule)
        cat_session.flush()
        cat_session.refresh(rule)

        txn = _create_transaction(cat_session, account, statement, "UBER TRIP 12345")
        result = categorize_transaction(txn, [rule], {}, {})
        assert result.source == "rule"
        assert result.category_id == cat.id

    def test_priority_order_is_respected(self, cat_session: Session) -> None:
        """Lower priority number wins when multiple rules match."""
        _user, account, statement = _create_test_data(cat_session)
        cat_transport = Category(name="Transportation", kind="expense")
        cat_dining = Category(name="Dining", kind="expense")
        cat_session.add_all([cat_transport, cat_dining])
        cat_session.flush()

        # Lower priority number = higher precedence
        rule_high = CategorizationRule(
            category_id=cat_transport.id,
            name="Uber transport",
            rule_type="keyword",
            pattern="uber",
            priority=10,
            enabled=True,
        )
        rule_low = CategorizationRule(
            category_id=cat_dining.id,
            name="Uber eats dining",
            rule_type="keyword",
            pattern="uber",
            priority=100,
            enabled=True,
        )
        cat_session.add_all([rule_high, rule_low])
        cat_session.flush()
        cat_session.refresh(rule_high)
        cat_session.refresh(rule_low)

        txn = _create_transaction(cat_session, account, statement, "UBER EATS PEDIDO")
        # Rules must be passed sorted by priority
        rules = sorted([rule_high, rule_low], key=lambda r: r.priority)
        result = categorize_transaction(txn, rules, {}, {})
        assert result.category_id == cat_transport.id
        assert result.rule_id == rule_high.id

    def test_disabled_rule_is_skipped(self, cat_session: Session) -> None:
        """Disabled rules are not applied."""
        _user, account, statement = _create_test_data(cat_session)
        cat = Category(name="Groceries", kind="expense")
        cat_session.add(cat)
        cat_session.flush()

        rule = CategorizationRule(
            category_id=cat.id,
            name="Disabled rule",
            rule_type="keyword",
            pattern="supermercado",
            priority=100,
            enabled=False,
        )
        cat_session.add(rule)
        cat_session.flush()

        txn = _create_transaction(
            cat_session, account, statement, "COMPRA SUPERMERCADO EXITO"
        )
        result = categorize_transaction(txn, [rule], {}, {})
        assert result.source == "uncategorized"

    def test_uncategorized_fallback(self, cat_session: Session) -> None:
        """Transactions that match no rules remain uncategorized."""
        _user, account, statement = _create_test_data(cat_session)
        txn = _create_transaction(
            cat_session, account, statement, "RANDOM DESCRIPTION XYZ"
        )
        result = categorize_transaction(txn, [], {}, {})
        assert result.source == "uncategorized"
        assert result.category_id is None
        assert result.confidence == Decimal("0.0000")

    def test_invalid_regex_does_not_crash(self, cat_session: Session) -> None:
        """An invalid regex pattern does not raise, just fails to match."""
        _user, account, statement = _create_test_data(cat_session)
        cat = Category(name="Test", kind="expense")
        cat_session.add(cat)
        cat_session.flush()

        rule = CategorizationRule(
            category_id=cat.id,
            name="Bad regex",
            rule_type="regex",
            pattern="[invalid(",
            priority=100,
            enabled=True,
        )
        cat_session.add(rule)
        cat_session.flush()

        txn = _create_transaction(cat_session, account, statement, "test description")
        result = categorize_transaction(txn, [rule], {}, {})
        assert result.source == "uncategorized"


class TestBatchCategorization:
    """Test batch categorization with database loading."""

    def test_categorize_batch(self, cat_session: Session) -> None:
        """Categorize multiple transactions in one call."""
        _user, account, statement = _create_test_data(cat_session)
        cat = Category(name="Groceries", kind="expense")
        cat_session.add(cat)
        cat_session.flush()

        rule = CategorizationRule(
            category_id=cat.id,
            name="Exito keyword",
            rule_type="keyword",
            pattern="exito",
            priority=100,
            enabled=True,
        )
        cat_session.add(rule)
        cat_session.flush()

        txn1 = _create_transaction(cat_session, account, statement, "COMPRA EXITO 123")
        txn2 = _create_transaction(cat_session, account, statement, "PAGO NETFLIX")
        cat_session.flush()

        results = categorize_transactions(cat_session, [txn1, txn2])
        assert results[0].source == "rule"
        assert results[0].category_id == cat.id
        assert results[1].source == "uncategorized"


# ─── Default Categories Seeding ─────────────────────────────────────────────


class TestDefaultCategories:
    """Test seeding of default categories and rules."""

    def test_seed_creates_categories(self, cat_session: Session) -> None:
        categories = seed_default_categories(cat_session)
        assert len(categories) >= 15
        cat_session.commit()

        # Second seed is idempotent
        categories2 = seed_default_categories(cat_session)
        assert len(categories2) == len(categories)

    def test_seed_creates_rules(self, cat_session: Session) -> None:
        seed_default_categories(cat_session)
        cat_session.flush()
        rules = seed_default_rules(cat_session)
        assert len(rules) > 0
        cat_session.commit()

        # Idempotent
        rules2 = seed_default_rules(cat_session)
        assert len(rules2) == 0


# ─── API Integration Tests ──────────────────────────────────────────────────


class TestCategoryAPI:
    """Test category CRUD endpoints."""

    def test_create_and_list_categories(self, cat_client: TestClient) -> None:
        resp = cat_client.post(
            "/categories",
            json={"name": "Groceries", "kind": "expense"},
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["name"] == "Groceries"
        assert data["kind"] == "expense"
        assert "id" in data

        resp = cat_client.get("/categories")
        assert resp.status_code == 200
        assert len(resp.json()) == 1

    def test_create_duplicate_category_fails(self, cat_client: TestClient) -> None:
        cat_client.post("/categories", json={"name": "Food", "kind": "expense"})
        resp = cat_client.post("/categories", json={"name": "Food", "kind": "expense"})
        assert resp.status_code == 409

    def test_update_category(self, cat_client: TestClient) -> None:
        resp = cat_client.post("/categories", json={"name": "Old", "kind": "expense"})
        cat_id = resp.json()["id"]
        resp = cat_client.patch(f"/categories/{cat_id}", json={"name": "New"})
        assert resp.status_code == 200
        assert resp.json()["name"] == "New"

    def test_delete_category(self, cat_client: TestClient) -> None:
        resp = cat_client.post(
            "/categories", json={"name": "ToDelete", "kind": "expense"}
        )
        cat_id = resp.json()["id"]
        resp = cat_client.delete(f"/categories/{cat_id}")
        assert resp.status_code == 204

        resp = cat_client.get(f"/categories/{cat_id}")
        assert resp.status_code == 404

    def test_filter_by_kind(self, cat_client: TestClient) -> None:
        cat_client.post("/categories", json={"name": "Salary", "kind": "income"})
        cat_client.post("/categories", json={"name": "Food", "kind": "expense"})
        resp = cat_client.get("/categories", params={"kind": "income"})
        assert resp.status_code == 200
        assert all(c["kind"] == "income" for c in resp.json())

    def test_seed_endpoint(self, cat_client: TestClient) -> None:
        resp = cat_client.post("/categories/seed")
        assert resp.status_code == 201
        data = resp.json()
        assert data["total_categories"] >= 15
        assert data["rules_created"] > 0


class TestRuleAPI:
    """Test categorization rule CRUD endpoints."""

    def test_create_and_list_rules(self, cat_client: TestClient) -> None:
        # Create a category first
        cat_resp = cat_client.post(
            "/categories", json={"name": "Transport", "kind": "expense"}
        )
        cat_id = cat_resp.json()["id"]

        resp = cat_client.post(
            "/categorization-rules",
            json={
                "category_id": cat_id,
                "name": "Uber keyword",
                "rule_type": "keyword",
                "pattern": "uber",
                "priority": 100,
            },
        )
        assert resp.status_code == 201
        assert resp.json()["name"] == "Uber keyword"

        resp = cat_client.get("/categorization-rules")
        assert resp.status_code == 200
        assert len(resp.json()) == 1

    def test_invalid_rule_type_rejected(self, cat_client: TestClient) -> None:
        cat_resp = cat_client.post(
            "/categories", json={"name": "Test", "kind": "expense"}
        )
        cat_id = cat_resp.json()["id"]

        resp = cat_client.post(
            "/categorization-rules",
            json={
                "category_id": cat_id,
                "name": "Bad rule",
                "rule_type": "invalid_type",
                "pattern": "test",
            },
        )
        assert resp.status_code == 422

    def test_update_rule(self, cat_client: TestClient) -> None:
        cat_resp = cat_client.post(
            "/categories", json={"name": "Cat", "kind": "expense"}
        )
        cat_id = cat_resp.json()["id"]

        rule_resp = cat_client.post(
            "/categorization-rules",
            json={
                "category_id": cat_id,
                "name": "Rule 1",
                "rule_type": "keyword",
                "pattern": "old",
            },
        )
        rule_id = rule_resp.json()["id"]

        resp = cat_client.patch(
            f"/categorization-rules/{rule_id}",
            json={"pattern": "new", "enabled": False},
        )
        assert resp.status_code == 200
        assert resp.json()["pattern"] == "new"
        assert resp.json()["enabled"] is False

    def test_delete_rule(self, cat_client: TestClient) -> None:
        cat_resp = cat_client.post(
            "/categories", json={"name": "Del", "kind": "expense"}
        )
        cat_id = cat_resp.json()["id"]

        rule_resp = cat_client.post(
            "/categorization-rules",
            json={
                "category_id": cat_id,
                "name": "To delete",
                "rule_type": "keyword",
                "pattern": "test",
            },
        )
        rule_id = rule_resp.json()["id"]

        resp = cat_client.delete(f"/categorization-rules/{rule_id}")
        assert resp.status_code == 204

    def test_filter_rules_by_category(self, cat_client: TestClient) -> None:
        cat1 = cat_client.post(
            "/categories", json={"name": "Cat1", "kind": "expense"}
        ).json()["id"]
        cat2 = cat_client.post(
            "/categories", json={"name": "Cat2", "kind": "expense"}
        ).json()["id"]

        cat_client.post(
            "/categorization-rules",
            json={
                "category_id": cat1,
                "name": "R1",
                "rule_type": "keyword",
                "pattern": "a",
            },
        )
        cat_client.post(
            "/categorization-rules",
            json={
                "category_id": cat2,
                "name": "R2",
                "rule_type": "keyword",
                "pattern": "b",
            },
        )

        resp = cat_client.get("/categorization-rules", params={"category_id": cat1})
        assert len(resp.json()) == 1
        assert resp.json()[0]["category_id"] == cat1
