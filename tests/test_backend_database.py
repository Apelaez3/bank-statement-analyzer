from decimal import Decimal
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, select
from sqlalchemy.orm import Session

from bank_analyzer_backend.database import Base, create_database_engine
from bank_analyzer_backend.models import (
    Account,
    Category,
    Statement,
    Transaction,
    User,
)


def test_models_store_money_as_decimal() -> None:
    engine = create_database_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as session:
        user = User(display_name="Synthetic user")
        account = Account(
            user=user,
            institution_name="Synthetic Bank",
            masked_account_number="****1234",
            currency="COP",
        )
        statement = Statement(
            account=account,
            opening_balance=Decimal("1000.00"),
            closing_balance=Decimal("875.25"),
            currency="COP",
        )
        category = Category(name="Groceries", kind="expense")
        transaction = Transaction(
            statement=statement,
            account=account,
            category=category,
            description="Synthetic market purchase",
            amount=Decimal("-124.75"),
            debit_amount=Decimal("124.75"),
            currency="COP",
        )
        session.add(transaction)
        session.commit()

        stored = session.scalars(select(Transaction)).one()

    assert stored.amount == Decimal("-124.75")
    assert stored.debit_amount == Decimal("124.75")
    assert not isinstance(stored.amount, float)


def test_initial_migration_runs_from_empty_database(tmp_path: Path) -> None:
    db_path = tmp_path / "migration.sqlite"
    alembic_cfg = Config("apps/backend/alembic.ini")
    alembic_cfg.set_main_option("script_location", "apps/backend/migrations")
    alembic_cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db_path}")

    command.upgrade(alembic_cfg, "head")

    engine = create_database_engine(f"sqlite:///{db_path}")
    table_names = set(inspect(engine).get_table_names())

    assert {
        "users",
        "accounts",
        "statements",
        "uploaded_files",
        "transactions",
        "categories",
        "categorization_rules",
        "merchant_mappings",
        "transaction_splits",
        "validation_results",
        "generated_reports",
        "user_corrections",
        "processing_jobs",
    }.issubset(table_names)
