from io import BytesIO

from fastapi.testclient import TestClient
from reportlab.pdfgen import canvas

from bank_analyzer_backend.document_analysis import PageExtraction, DocumentInspection
from bank_analyzer_backend.reconciliation import reconcile_transactions
from bank_analyzer_backend.transaction_parsing import parse_transactions


def inspection_from_text(text: str) -> DocumentInspection:
    return DocumentInspection(
        page_count=1,
        selectable_text=True,
        image_based=False,
        ocr_likely_required=False,
        ocr_available=False,
        probable_statement_period=None,
        probable_currency="COP",
        probable_bank_identifier=None,
        extraction_confidence=0.95,
        pages=[
            PageExtraction(
                page_number=1,
                method="embedded_text",
                text=text,
                confidence=0.95,
                requires_review=False,
            )
        ],
    )


def synthetic_reconciled_text(closing_balance: str = "1080.00") -> str:
    return "\n".join(
        [
            "Opening Balance 1000.00",
            "Total Debits 120.00",
            "Total Credits 200.00",
            f"Closing Balance {closing_balance}",
            "2026-01-01 Grocery DEBIT COP 120.00 BAL 880.00",
            "2026-01-02 Payroll CREDIT COP 200.00 BAL 1080.00",
        ]
    )


def synthetic_reconciled_pdf(closing_balance: str = "1080.00") -> bytes:
    buffer = BytesIO()
    pdf = canvas.Canvas(buffer)
    y = 760
    for line in synthetic_reconciled_text(closing_balance).splitlines():
        pdf.drawString(40, y, line)
        y -= 18
    pdf.save()
    return buffer.getvalue()


def upload_pdf(client: TestClient, filename: str, content: bytes) -> str:
    response = client.post(
        "/uploads",
        files={"files": (filename, content, "application/pdf")},
    )
    assert response.status_code == 200
    return str(response.json()["files"][0]["uploaded_file_id"])


def test_reconciled_statement_has_no_issues() -> None:
    inspection = inspection_from_text(synthetic_reconciled_text())
    summary = reconcile_transactions(inspection, parse_transactions(inspection))

    assert summary.verified is True
    assert summary.total_debits.to_eng_string() == "120.00"
    assert summary.total_credits.to_eng_string() == "200.00"
    assert summary.expected_closing_balance.to_eng_string() == "1080.00"
    assert summary.reconciliation_difference.to_eng_string() == "0.00"
    assert summary.issues == []


def test_altered_closing_balance_produces_warning() -> None:
    inspection = inspection_from_text(
        synthetic_reconciled_text(closing_balance="1070.00")
    )
    summary = reconcile_transactions(inspection, parse_transactions(inspection))

    assert summary.verified is False
    assert summary.reconciliation_difference.to_eng_string() == "-10.00"
    assert any(issue.check_name == "closing_balance" for issue in summary.issues)


def test_reconciliation_endpoint(upload_client: TestClient) -> None:
    uploaded_file_id = upload_pdf(
        upload_client,
        "reconciled.pdf",
        synthetic_reconciled_pdf(),
    )

    response = upload_client.get(f"/uploads/{uploaded_file_id}/reconciliation")

    assert response.status_code == 200
    payload = response.json()
    assert payload["verified"] is True
    assert payload["opening_balance"] == "1000.00"
    assert payload["closing_balance"] == "1080.00"
    assert payload["total_debits"] == "120.00"
    assert payload["total_credits"] == "200.00"
    assert payload["issues"] == []
