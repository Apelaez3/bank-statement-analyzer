from collections.abc import Generator
from datetime import date
from decimal import Decimal

import pytest
from bank_analyzer_backend.config import Settings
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
from bank_analyzer_backend.services.ai import AiService, get_ai_service
from bank_analyzer_backend.services.ai.aggregation import AiFilters
from bank_analyzer_backend.services.ai.analytics_chat import answer_from_analytics
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session


@pytest.fixture
def financial_session() -> Generator[Session, None, None]:
    engine = create_database_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        user = User(display_name="Synthetic user")
        account = Account(user=user, institution_name="Synthetic bank")
        statement = Statement(account=account)
        dining = Category(name="Dining", kind="expense")
        shopping = Category(name="Shopping", kind="expense")
        card_payment = Category(name="Card Payments", kind="expense")
        november = date(2026, 11, 10)

        def expenses(
            amount: str,
            category: Category,
            transaction_date: date = november,
            status: str = "active",
        ) -> Transaction:
            value = Decimal(amount)
            return Transaction(
                account=account,
                statement=statement,
                category=category,
                currency="COP",
                description="Synthetic expense",
                amount=value,
                debit_amount=value,
                status=status,
                transaction_date=transaction_date,
            )

        split = expenses("45", shopping, status="split")
        session.add_all(
            [
                expenses("75.50", dining),
                expenses("1000", dining, status="excluded"),
                expenses("300", dining, date(2026, 10, 31)),
                expenses("400", card_payment),
                TransactionSplit(
                    transaction=split, category=dining, amount=Decimal(25)
                ),
                TransactionSplit(
                    transaction=split, category=shopping, amount=Decimal(20)
                ),
            ]
        )
        session.commit()
        yield session
    engine.dispose()


def test_category_answer_matches_dashboard_and_skips_provider(
    financial_session: Session,
) -> None:
    app = create_app()
    app.dependency_overrides[get_db_session] = lambda: financial_session
    app.dependency_overrides[get_ai_service] = lambda: AiService(
        Settings(ai_provider="unconfigured")
    )
    with TestClient(app) as client:
        chat = client.post(
            "/ai/chat",
            json={"question": "¿Cuánto gasté en restaurantes en noviembre de 2026?"},
        )
        dashboard = client.get(
            "/analytics", params={"date_from": "2026-11-01", "date_to": "2026-11-30"}
        )
        fallback = client.post(
            "/ai/chat",
            json={"question": "Explica mis gastos y cómo podría reducirlos."},
        )

    assert chat.status_code == 200
    assert dashboard.status_code == 200
    dining = next(
        row
        for row in dashboard.json()["spending_by_category"]
        if row["category_name"] == "Dining"
    )
    assert dining["total"] == "100.50"
    assert chat.json() == {
        "source": "analytics",
        "result": {
            "answer": "Gasto en Restaurantes: COP 100,50.",
            "supporting_data": ["Periodo: 2026-11-01 al 2026-11-30"],
            "limitations": [],
        },
    }
    assert fallback.status_code == 503


@pytest.mark.parametrize(
    ("question", "answer"),
    [
        ("¿Cuánto gasté el mes pasado?", "Gasto total: COP 120,50."),
        ("¿Cuántos movimientos hay en noviembre?", "Movimientos: 3."),
        ("How much did I spend in November 2026?", "Total spending: COP 120.50."),
        (
            "¿Cuánto gasté en diciembre de 2026?",
            "No hay movimientos para este periodo.",
        ),
    ],
)
def test_common_questions_use_calendar_periods(
    financial_session: Session, question: str, answer: str
) -> None:
    result = answer_from_analytics(
        financial_session, question, AiFilters(), today=date(2026, 12, 20)
    )
    assert result is not None and result["answer"] == answer


def test_question_intersects_the_selected_dates(financial_session: Session) -> None:
    result = answer_from_analytics(
        financial_session,
        "¿Cuánto gasté en octubre de 2026?",
        AiFilters(date_from=date(2026, 11, 1), date_to=date(2026, 11, 30)),
    )
    assert result is not None
    assert (
        result["answer"]
        == "El periodo de la pregunta no coincide con el filtro de fechas."
    )


def test_does_not_guess_for_comparisons(financial_session: Session) -> None:
    assert (
        answer_from_analytics(
            financial_session,
            "¿Cuánto gasté en restaurantes en noviembre comparado con octubre?",
            AiFilters(),
        )
        is None
    )
