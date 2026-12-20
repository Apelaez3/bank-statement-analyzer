from collections import Counter
from collections.abc import Generator
from datetime import UTC, datetime, timedelta
from io import BytesIO
from pathlib import Path
from threading import Event
from time import monotonic, sleep
from typing import Any

import pytest
from bank_analyzer_backend.config import get_settings
from bank_analyzer_backend.database import Base, create_database_engine, get_db_session
from bank_analyzer_backend.document_analysis import DocumentInspection
from bank_analyzer_backend.main import create_app
from bank_analyzer_backend.models import (
    ProcessingJob,
    Statement,
    Transaction,
    UploadedFile,
)
from bank_analyzer_backend.parser_adapters import GenericPdfParserAdapter
from bank_analyzer_backend.statement_worker import CLAIM_TIMEOUT, process_next_statement
from fastapi.testclient import TestClient
from reportlab.pdfgen import canvas
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker
from test_backend_extraction import synthetic_text_pdf
from test_backend_transaction_parsing import synthetic_transaction_pdf


@pytest.fixture
def processing_sessions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Generator[sessionmaker[Session], None, None]:
    monkeypatch.setenv("BANK_ANALYZER_UPLOAD_DIR", str(tmp_path / "uploads"))
    get_settings.cache_clear()
    engine = create_database_engine(f"sqlite:///{tmp_path / 'queue.db'}")
    Base.metadata.create_all(engine)
    try:
        yield sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    finally:
        engine.dispose()
        get_settings.cache_clear()


def wait_for_uploads(client: TestClient) -> dict[str, Any]:
    deadline = monotonic() + 5
    while monotonic() < deadline:
        files = client.get("/uploads").json()
        if files and all(
            file["job_status"] in {"completed", "failed"} for file in files
        ):
            return {file["original_filename"]: file for file in files}
        sleep(0.02)
    pytest.fail("The statement jobs did not finish")


def test_background_import_reuses_results_and_retries_saved_pdf(
    processing_sessions: sessionmaker[Session], monkeypatch: pytest.MonkeyPatch
) -> None:
    original_inspect = GenericPdfParserAdapter.inspect
    started = Event()
    release = Event()
    inspections: Counter[Path] = Counter()

    def inspect_pdf(adapter: GenericPdfParserAdapter, path: Path) -> DocumentInspection:
        inspections[path] += 1
        if not started.is_set():
            started.set()
            assert release.wait(5)
            raise OSError("Synthetic first-attempt failure")
        return original_inspect(adapter, path)

    monkeypatch.setattr(GenericPdfParserAdapter, "inspect", inspect_pdf)
    app = create_app(processing_sessions=processing_sessions)

    def override_session() -> Generator[Session, None, None]:
        with processing_sessions() as session:
            yield session

    app.dependency_overrides[get_db_session] = override_session
    pdf = synthetic_transaction_pdf()
    with TestClient(app) as client:
        response = client.post(
            "/uploads",
            files=[
                ("files", ("statement.pdf", pdf, "application/pdf")),
                ("files", ("other.pdf", synthetic_text_pdf(), "application/pdf")),
                ("files", ("copy.pdf", pdf, "application/pdf")),
            ],
        )
        try:
            response.raise_for_status()
            files = response.json()["files"]
            assert [file["status"] for file in files] == [
                "accepted",
                "accepted",
                "duplicate",
            ]
            assert started.wait(5)
            assert "processing" in {
                file["job_status"] for file in client.get("/uploads").json()
            }
        finally:
            release.set()

        history = wait_for_uploads(client)
        failed = next(
            file for file in history.values() if file["job_status"] == "failed"
        )
        other = next(
            file for file in history.values() if file["job_status"] == "completed"
        )
        assert other["transaction_count"] > 0
        base = f"/uploads/{failed['uploaded_file_id']}"
        assert client.post(f"{base}/retry").status_code == 202
        assert client.post(f"{base}/retry").status_code == 202
        history = wait_for_uploads(client)
        assert all(file["job_status"] == "completed" for file in history.values())
        assert client.post(f"{base}/retry").json() == {"job_status": "completed"}
        count = history[failed["original_filename"]]["transaction_count"]

        with processing_sessions() as session:
            assert session.scalar(select(func.count(Statement.id))) == 2
            assert session.scalar(select(func.count(Transaction.id))) == sum(
                file["transaction_count"] for file in history.values()
            )
            assert session.scalar(select(func.count(ProcessingJob.id))) == 2

    with TestClient(app) as client:
        assert (
            client.get(f"{base}/details").json()["preview"]["transaction_count"]
            == count
        )
        assert client.get(f"{base}/inspection").json()["pages"][0]["text"]
        assert (
            client.get(f"{base}/transactions/preview").json()["transaction_count"]
            == count
        )
        assert client.get(f"{base}/reconciliation").json()["transaction_count"] == count
        assert (
            client.post(f"{base}/transactions/commit").json()["committed_count"]
            == count
        )
        assert sorted(inspections.values()) == [1, 2]


def test_worker_reclaims_an_interrupted_attempt(
    processing_sessions: sessionmaker[Session],
) -> None:
    settings = get_settings()
    settings.upload_dir.mkdir()
    (settings.upload_dir / "saved.pdf").write_bytes(synthetic_transaction_pdf())
    with processing_sessions.begin() as session:
        upload = UploadedFile(
            original_filename="saved.pdf",
            stored_filename="saved.pdf",
            content_type="application/pdf",
            sha256="0" * 64,
            size_bytes=1,
        )
        session.add(
            ProcessingJob(
                uploaded_file=upload,
                job_type="statement_processing",
                status="processing",
                attempts=1,
                started_at=datetime.now(UTC) - CLAIM_TIMEOUT - timedelta(seconds=1),
            )
        )

    assert process_next_statement(processing_sessions)
    assert not process_next_statement(processing_sessions)
    with processing_sessions() as session:
        job = session.scalars(select(ProcessingJob)).one()
        assert (job.status, job.attempts, job.transaction_count) == ("completed", 2, 5)
        assert session.scalar(select(func.count(Transaction.id))) == 5


def test_worker_imports_rappi_account_movements(
    processing_sessions: sessionmaker[Session],
) -> None:
    buffer = BytesIO()
    pdf = canvas.Canvas(buffer)
    pages = [
        [
            "Extracto de tu RappiCuenta",
            "Saldo anterior $1,000.00",
            "Saldo total +$2,699.75",
            "Fecha Descripción Valor",
            "30 Oct 2026 Depósito desde llave +$2,000.00",
            "31 Oct 2026 Pago de tarjeta -$300.00",
        ],
        [
            "01 Nov. 2026 Impuesto GMF (4X1000) -$0.25",
            "RappiPay Compañía de Financiamiento S.A.",
        ],
    ]
    for lines in pages:
        for index, line in enumerate(lines):
            pdf.drawString(40, 760 - 18 * index, line)
        pdf.showPage()
    pdf.save()

    app = create_app(processing_sessions=processing_sessions)

    def override_session() -> Generator[Session, None, None]:
        with processing_sessions() as session:
            yield session

    app.dependency_overrides[get_db_session] = override_session
    with TestClient(app) as client:
        response = client.post(
            "/uploads",
            files={"files": ("statement.pdf", buffer.getvalue(), "application/pdf")},
        )
        response.raise_for_status()
        entry = wait_for_uploads(client)["statement.pdf"]
        assert (entry["job_status"], entry["transaction_count"]) == ("completed", 3)
        details = client.get(f"/uploads/{entry['uploaded_file_id']}/details").json()
        assert details["inspection"]["probable_bank_identifier"] == "RappiPay"
        assert details["inspection"]["probable_currency"] == "COP"
        assert details["reconciliation"]["verified"]
        transactions = details["preview"]["transactions"]
        assert [row["amount"] for row in transactions] == [
            "2000.00",
            "-300.00",
            "-0.25",
        ]
        assert transactions[0]["credit"] == "2000.00"
        assert transactions[1]["debit"] == "300.00"
        assert transactions[2]["transaction_date"] == "2026-11-01"
        assert transactions[2]["description"] == "Impuesto GMF (4X1000)"
        assert transactions[2]["source_page"] == 2
