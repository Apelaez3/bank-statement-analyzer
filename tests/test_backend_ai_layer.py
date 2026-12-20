"""Tests for the lightweight AI layer MVP."""

from __future__ import annotations

from collections.abc import Generator
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from bank_analyzer_backend.config import Settings, get_settings
from bank_analyzer_backend.database import Base, create_database_engine, get_db_session
from bank_analyzer_backend.main import create_app
from bank_analyzer_backend.models import Account, Category, Statement, Transaction, User
from bank_analyzer_backend.services.ai import AiService, get_ai_service


class FakeAiProvider:
    provider_name = "fake"
    model = "fake-model"

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    def generate_json(
        self,
        *,
        system_prompt: str,
        user_payload: dict[str, Any],
        schema: dict[str, Any],
    ) -> dict[str, Any]:
        self.calls.append(
            {
                "system_prompt": system_prompt,
                "user_payload": user_payload,
                "schema": schema,
            }
        )
        title = schema["title"]
        if title == "merchant_classifications":
            return {
                "classifications": [
                    {
                        "normalized_merchant": item["normalized_merchant"],
                        "merchant": "Exito"
                        if "exito" in item["normalized_merchant"]
                        else "Netflix",
                        "category": (
                            "Groceries"
                            if "exito" in item["normalized_merchant"]
                            else "Subscriptions"
                        ),
                        "subcategory": (
                            "Supermarket"
                            if "exito" in item["normalized_merchant"]
                            else "Streaming"
                        ),
                        "confidence": 0.98,
                    }
                    for item in user_payload["merchants"]
                ]
            }
        if title == "monthly_insights":
            return {
                "summary": "Expenses were concentrated in groceries and subscriptions.",
                "insights": ["Groceries were the largest category."],
                "risks": ["One subscription appears recurring."],
            }
        if title == "financial_chat_answer":
            return {
                "answer": "Restaurant spending was not present in the aggregate data.",
                "supporting_data": ["Restaurants: 0.00"],
                "limitations": [],
            }
        if title == "smart_recommendations":
            return {
                "recommendations": [
                    {
                        "title": "Review subscriptions",
                        "reason": "Recurring expenses were detected.",
                        "suggested_action": "Confirm every subscription is still used.",
                        "priority": "medium",
                    }
                ]
            }
        if title == "executive_summary":
            return {
                "headline": "June financial summary",
                "summary": "Cash flow was positive.",
                "key_points": ["Income exceeded expenses."],
            }
        raise AssertionError(f"Unexpected schema: {title}")


@pytest.fixture
def ai_client(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Generator[tuple[TestClient, FakeAiProvider], None, None]:
    get_settings.cache_clear()
    monkeypatch.setenv("BANK_ANALYZER_UPLOAD_DIR", str(tmp_path / "uploads"))
    engine = create_database_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    app = create_app()
    provider = FakeAiProvider()

    with session_factory() as session:
        _seed_ai_data(session)
        session.commit()

    def override_session() -> Generator[Session, None, None]:
        with session_factory() as session:
            yield session

    def override_ai_service() -> AiService:
        return AiService(Settings(ai_prompt_version="test-ai-v1"), provider=provider)

    app.dependency_overrides[get_db_session] = override_session
    app.dependency_overrides[get_ai_service] = override_ai_service
    with TestClient(app) as client:
        yield client, provider
    get_settings.cache_clear()


def _seed_ai_data(session: Session) -> None:
    user = User(display_name="AI Test")
    session.add(user)
    session.flush()
    account = Account(user_id=user.id, institution_name="AI Bank")
    session.add(account)
    session.flush()
    statement = Statement(account_id=account.id, status="parsed")
    session.add(statement)
    session.flush()
    salary = Category(name="Salary", kind="income")
    session.add(salary)
    session.flush()
    rows = [
        ("PAYROLL", "3000.00", date(2026, 6, 1), salary.id),
        ("POS EXITO POBLADO", "-84.50", date(2026, 6, 2), None),
        ("POS EXITO POBLADO 2", "-40.00", date(2026, 6, 9), None),
        ("NETFLIX", "-18.00", date(2026, 6, 3), None),
        ("NETFLIX", "-18.00", date(2026, 6, 25), None),
    ]
    for description, amount, txn_date, category_id in rows:
        decimal_amount = Decimal(amount)
        session.add(
            Transaction(
                statement_id=statement.id,
                account_id=account.id,
                description=description,
                amount=decimal_amount,
                debit_amount=abs(decimal_amount) if decimal_amount < 0 else None,
                credit_amount=decimal_amount if decimal_amount > 0 else None,
                transaction_date=txn_date,
                category_id=category_id,
                status="active",
            )
        )


def test_classification_batches_unique_merchants_and_reuses_cache(
    ai_client: tuple[TestClient, FakeAiProvider],
) -> None:
    client, provider = ai_client

    first = client.post("/ai/classify-transactions", json={"batch_size": 10})
    second = client.post("/ai/classify-transactions", json={"batch_size": 10})

    assert first.status_code == 200
    assert second.status_code == 200
    first_body = first.json()
    second_body = second.json()
    assert first_body["total_transactions"] == 4
    assert first_body["unique_merchants"] == 2
    assert first_body["ai_requests"] == 1
    assert second_body["ai_requests"] == 0
    assert second_body["cached_merchants"] == 2
    assert len(provider.calls) == 1
    assert len(provider.calls[0]["user_payload"]["merchants"]) == 2
    classifications = {item["merchant"]: item for item in first_body["classifications"]}
    assert classifications["Exito"]["category"] == "Groceries"
    assert classifications["Exito"]["ai_version"] == "fake-model"


def test_monthly_insights_chat_and_recommendations_use_aggregates(
    ai_client: tuple[TestClient, FakeAiProvider],
) -> None:
    client, provider = ai_client

    insights = client.post("/ai/insights/monthly", json={"year": 2026, "month": 6})
    chat = client.post(
        "/ai/chat", json={"question": "What explains the pattern in my expenses?"}
    )
    recommendations = client.post(
        "/ai/recommendations",
        json={
            "date_from": "2026-06-01",
            "date_to": "2026-06-30",
        },
    )

    assert insights.status_code == 200
    assert chat.status_code == 200
    assert recommendations.status_code == 200
    assert insights.json()["result"]["insights"]
    assert chat.json()["result"]["answer"]
    assert chat.json()["source"] == "ai"
    assert (
        recommendations.json()["result"]["recommendations"][0]["priority"] == "medium"
    )
    aggregate_payloads = [
        call["user_payload"]
        for call in provider.calls
        if "financial_summary" in call["user_payload"]
    ]
    assert aggregate_payloads
    assert "categories" in aggregate_payloads[0]["financial_summary"]
    assert "largest_expenses" in aggregate_payloads[0]["financial_summary"]


def test_executive_report_returns_monthly_html(
    ai_client: tuple[TestClient, FakeAiProvider],
) -> None:
    client, _provider = ai_client

    response = client.post("/ai/reports/monthly.html", json={"year": 2026, "month": 6})

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert "Executive Financial Report 2026-06" in response.text
    assert "AI Summary" in response.text
    assert "Recommendations" in response.text
    assert "<script" not in response.text.lower()
