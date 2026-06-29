"""Tests for CSV, XLSX, and standalone HTML exports — Sprint 11."""

from __future__ import annotations

import csv
import io
import zipfile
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
    UserCorrection,
    ValidationResult,
)


@pytest.fixture
def export_client(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Generator[TestClient, None, None]:
    get_settings.cache_clear()
    monkeypatch.setenv("BANK_ANALYZER_UPLOAD_DIR", str(tmp_path / "uploads"))
    engine = create_database_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    app = create_app()

    with session_factory() as session:
        _seed_export_data(session)
        session.commit()

    def override_session() -> Generator[Session, None, None]:
        with session_factory() as session:
            yield session

    app.dependency_overrides[get_db_session] = override_session
    with TestClient(app) as client:
        yield client
    get_settings.cache_clear()


def _seed_export_data(session: Session) -> None:
    user = User(display_name="Export User")
    session.add(user)
    session.flush()
    account = Account(
        user_id=user.id,
        institution_name="Export Bank",
        account_name="Checking",
        masked_account_number="1234567890123456",
        currency="COP",
    )
    session.add(account)
    session.flush()
    statement = Statement(
        account_id=account.id,
        period_start=date(2026, 6, 1),
        period_end=date(2026, 6, 30),
        status="parsed",
    )
    session.add(statement)
    session.flush()
    salary = Category(name="Salary", kind="income")
    groceries = Category(name="Groceries", kind="expense")
    session.add_all([salary, groceries])
    session.flush()

    income = Transaction(
        account_id=account.id,
        statement_id=statement.id,
        description="PAYROLL",
        amount=Decimal("2000.00"),
        credit_amount=Decimal("2000.00"),
        transaction_date=date(2026, 6, 1),
        category_id=salary.id,
        categorization_confidence=Decimal("0.9500"),
        status="active",
        user_confirmed=True,
    )
    dangerous = Transaction(
        account_id=account.id,
        statement_id=statement.id,
        description='=HYPERLINK("http://example.test","open")',
        amount=Decimal("-120.00"),
        debit_amount=Decimal("120.00"),
        transaction_date=date(2026, 6, 10),
        category_id=groceries.id,
        categorization_confidence=Decimal("0.5000"),
        status="active",
        user_confirmed=False,
    )
    html_text = Transaction(
        account_id=account.id,
        statement_id=statement.id,
        description="<script>alert('x')</script>",
        amount=Decimal("-50.00"),
        debit_amount=Decimal("50.00"),
        transaction_date=date(2026, 6, 15),
        category_id=groceries.id,
        categorization_confidence=Decimal("0.9500"),
        status="active",
    )
    excluded = Transaction(
        account_id=account.id,
        statement_id=statement.id,
        description="EXCLUDED SHOULD NOT EXPORT",
        amount=Decimal("-999.00"),
        debit_amount=Decimal("999.00"),
        transaction_date=date(2026, 6, 20),
        status="excluded",
    )
    session.add_all([income, dangerous, html_text, excluded])
    session.flush()
    session.add(
        UserCorrection(
            user_id=user.id,
            transaction_id=dangerous.id,
            field_name="description",
            original_value="raw",
            corrected_value=dangerous.description,
        )
    )
    session.add(
        ValidationResult(
            statement_id=statement.id,
            check_name="balance_check",
            severity="warning",
            status="failed",
            message="Synthetic balance mismatch.",
            difference_amount=Decimal("10.00"),
        )
    )


def test_csv_export_has_expected_columns_and_injection_protection(
    export_client: TestClient,
) -> None:
    response = export_client.get("/exports/transactions.csv?date_from=2026-06-10")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    rows = list(csv.DictReader(io.StringIO(response.text)))

    assert rows[0].keys() >= {
        "transaction_date",
        "description",
        "category",
        "amount",
        "account",
        "masked_account_number",
        "user_confirmed",
        "user_edit_count",
    }
    assert len(rows) == 2
    assert rows[0]["description"].startswith("'=HYPERLINK")
    assert "EXCLUDED SHOULD NOT EXPORT" not in response.text
    assert "1234567890123456" not in response.text
    assert "ending 3456" in response.text
    assert rows[0]["user_edit_count"] == "1"


def test_html_report_is_standalone_sanitized_and_masked(
    export_client: TestClient,
) -> None:
    response = export_client.get("/exports/report.html")

    assert response.status_code == 200
    body = response.text
    assert "<style>" in body
    assert "<script>" in body
    assert "const reportChartData" in body
    assert "https://cdn" not in body
    assert "Summary Indicators" in body
    assert "Transaction Table" in body
    assert "Recommendations" in body
    assert "Validation and Data Quality" in body
    assert "Privacy warning" not in body
    assert "portable local file" in body
    assert "1234567890123456" not in body
    assert "ending 3456" in body
    assert "<script>alert('x')</script>" not in body
    assert "&lt;script&gt;alert(&#x27;x&#x27;)&lt;/script&gt;" in body


def test_xlsx_report_is_valid_package_with_formatted_worksheets(
    export_client: TestClient,
) -> None:
    response = export_client.get("/exports/report.xlsx")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        names = set(archive.namelist())
        assert "[Content_Types].xml" in names
        assert "xl/workbook.xml" in names
        assert "xl/styles.xml" in names
        assert "xl/worksheets/sheet1.xml" in names
        assert "xl/worksheets/sheet2.xml" in names
        workbook = archive.read("xl/workbook.xml").decode()
        transactions = archive.read("xl/worksheets/sheet2.xml").decode()

    assert "Summary" in workbook
    assert "Transactions" in workbook
    assert "Recommendations" in workbook
    assert "Validation" in workbook
    assert "1234567890123456" not in transactions
    assert "ending 3456" in transactions
    assert "'=HYPERLINK" in transactions
