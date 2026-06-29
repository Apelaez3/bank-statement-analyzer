from io import BytesIO

from fastapi.testclient import TestClient
from reportlab.pdfgen import canvas

from bank_analyzer_backend.document_analysis import PageExtraction, DocumentInspection
from bank_analyzer_backend.transaction_parsing import (
    normalize_amount,
    parse_date,
    parse_transactions,
)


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


def synthetic_transaction_pdf() -> bytes:
    buffer = BytesIO()
    pdf = canvas.Canvas(buffer)
    lines = [
        "Date Description Debit Credit Balance",
        "2026-01-05 Grocery Store DEBIT COP 12,500.00 BAL 987,500.00 REF ABC123",
        "fresh produce and household items",
        "06/01/2026 Payroll CREDIT COP 1.500.000,00 BAL 2.487.500,00",
        "2026-01-07 Grocery Store DEBIT COP 12,500.00 BAL 2,475,000.00",
        "2026-01-07 Grocery Store DEBIT COP 12,500.00 BAL 2,475,000.00",
        "2026-01-08 Pending Card Charge DEBIT COP 10,00",
    ]
    y = 760
    for line in lines:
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


def test_normalizes_dates_and_amount_formats() -> None:
    assert parse_date("2026-01-05").isoformat() == "2026-01-05"
    assert parse_date("05/01/2026").isoformat() == "2026-01-05"
    assert normalize_amount("12,500.25").to_eng_string() == "12500.25"
    assert normalize_amount("1.500.000,00").to_eng_string() == "1500000.00"
    assert normalize_amount("(10,00)").to_eng_string() == "-10.00"


def test_parses_transactions_with_multiline_description_and_duplicates() -> None:
    transactions = parse_transactions(
        inspection_from_text(
            "\n".join(
                [
                    "Date Description Debit Credit Balance",
                    "2026-01-05 Grocery Store DEBIT COP 12,500.00 BAL 987,500.00 REF ABC123",
                    "fresh produce and household items",
                    "06/01/2026 Payroll CREDIT COP 1.500.000,00 BAL 2.487.500,00",
                    "2026-01-07 Grocery Store DEBIT COP 12,500.00 BAL 2,475,000.00",
                    "2026-01-07 Grocery Store DEBIT COP 12,500.00 BAL 2,475,000.00",
                ]
            )
        )
    )

    assert len(transactions) == 4
    assert (
        transactions[0].description == "Grocery Store fresh produce and household items"
    )
    assert transactions[0].debit.to_eng_string() == "12500.00"
    assert transactions[0].amount.to_eng_string() == "-12500.00"
    assert transactions[0].running_balance.to_eng_string() == "987500.00"
    assert transactions[0].reference == "ABC123"
    assert transactions[1].credit.to_eng_string() == "1500000.00"
    assert transactions[1].amount.to_eng_string() == "1500000.00"
    assert transactions[3].duplicate_candidate is True
    assert transactions[3].requires_review is True


def test_transaction_preview_endpoint(upload_client: TestClient) -> None:
    uploaded_file_id = upload_pdf(
        upload_client, "transactions.pdf", synthetic_transaction_pdf()
    )

    response = upload_client.get(f"/uploads/{uploaded_file_id}/transactions/preview")

    assert response.status_code == 200
    payload = response.json()
    assert payload["transaction_count"] == 5
    assert payload["review_count"] == 2
    assert payload["transactions"][0]["source_page"] == 1
    assert payload["transactions"][0]["currency"] == "COP"
    assert payload["transactions"][0]["amount"] == "-12500.00"
    assert payload["transactions"][1]["amount"] == "1500000.00"
    assert payload["transactions"][3]["duplicate_candidate"] is True
    assert payload["transactions"][4]["pending"] is True
