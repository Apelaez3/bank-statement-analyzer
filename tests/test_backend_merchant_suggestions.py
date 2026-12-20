from decimal import Decimal

from bank_analyzer_backend.config import Settings
from bank_analyzer_backend.database import Base, create_database_engine
from bank_analyzer_backend.models import Account, Statement, Transaction, User
from bank_analyzer_backend.services.ai import AiService
from bank_analyzer_backend.services.ai.aggregation import AiFilters
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from test_backend_ai_layer import FakeAiProvider, ai_client

ai_fixture = ai_client


def test_review_applies_or_dismisses_only_eligible_transactions(
    ai_fixture: tuple[TestClient, FakeAiProvider],
) -> None:
    client, provider = ai_fixture
    classification = client.post("/ai/classify-transactions", json={})
    classification.raise_for_status()
    suggestions = {
        item["merchant"]: item for item in classification.json()["classifications"]
    }
    groceries = suggestions["Exito"]
    streaming = suggestions["Netflix"]
    rows = client.get("/transactions").json()["transactions"]
    assert all(
        row["category_id"] is None for row in rows if row["description"] != "PAYROLL"
    )
    assert groceries["kind"] == streaming["kind"] == "expense"

    manual = client.post(
        "/categories", json={"name": "Market", "kind": "expense"}
    ).json()
    keep_manually_edited = groceries["transaction_ids"][0]
    response = client.patch(
        f"/transactions/{keep_manually_edited}", json={"category_id": manual["id"]}
    )
    response.raise_for_status()

    review_path = "/ai/classify-transactions/review"
    accept_groceries = {
        "normalized_merchant": groceries["normalized_merchant"],
        "transaction_ids": [
            *groceries["transaction_ids"],
            streaming["transaction_ids"][0],
        ],
        "action": "accept",
    }
    assert client.post(review_path, json=accept_groceries).json() == {
        "updated_count": 1
    }
    assert client.post(review_path, json=accept_groceries).json() == {
        "updated_count": 0
    }
    assert (
        client.get(f"/transactions/{keep_manually_edited}").json()["category_name"]
        == "Market"
    )
    reviewed = client.get(f"/transactions/{groceries['transaction_ids'][1]}").json()
    assert reviewed["category_name"] == "Groceries"
    assert reviewed["user_confirmed"] is True

    review_streaming = {
        "normalized_merchant": streaming["normalized_merchant"],
        "transaction_ids": [streaming["transaction_ids"][0]],
        "action": "reject",
    }
    assert client.post(review_path, json=review_streaming).json() == {
        "updated_count": 1
    }
    reloaded = client.post("/ai/classify-transactions", json={}).json()
    assert reloaded["ai_requests"] == 0
    assert (
        reloaded["classifications"][0]["transaction_ids"]
        == streaming["transaction_ids"][1:]
    )
    assert len(provider.calls) == 1
    assert client.post(
        review_path,
        json={
            **review_streaming,
            "transaction_ids": streaming["transaction_ids"][1:],
            "action": "accept",
            "category_id": manual["id"],
        },
    ).json() == {"updated_count": 1}
    assert not client.post("/ai/classify-transactions", json={}).json()[
        "classifications"
    ]


def test_ollama_suggestions_use_small_batches_and_handle_positive_debits() -> None:
    engine = create_database_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        account = Account(
            user=User(display_name="Synthetic User"), institution_name="Example"
        )
        statement = Statement(account=account)
        session.add_all(
            [
                Transaction(
                    statement=statement,
                    account=account,
                    description=f"Synthetic merchant {suffix}",
                    amount=Decimal(100),
                    debit_amount=Decimal(100),
                    user_confirmed=suffix == "confirmed",
                )
                for suffix in [
                    "alpha",
                    "beta",
                    "gamma",
                    "delta",
                    "epsilon",
                    "zeta",
                    "confirmed",
                ]
            ]
        )
        session.commit()
        provider = FakeAiProvider()
        service = AiService(Settings(ai_provider="ollama"), provider=provider)
        suggestions = service.classify_transactions(
            session, filters=AiFilters(), batch_size=20
        )
        assert suggestions.total_transactions == 6
        assert [len(call["user_payload"]["merchants"]) for call in provider.calls] == [
            5,
            1,
        ]
        assert all(
            set(merchant) == {"normalized_merchant", "merchant", "kind"}
            and merchant["kind"] == "expense"
            for call in provider.calls
            for merchant in call["user_payload"]["merchants"]
        )
        assert len(suggestions.classifications) == 6
        assert all(item.kind == "expense" for item in suggestions.classifications)
