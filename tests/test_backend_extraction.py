from io import BytesIO

from fastapi.testclient import TestClient
from pypdf import PdfWriter
from reportlab.pdfgen import canvas


def synthetic_text_pdf() -> bytes:
    buffer = BytesIO()
    pdf = canvas.Canvas(buffer)
    pdf.drawString(72, 740, "Synthetic Bank")
    pdf.drawString(72, 720, "Statement period 2026-01-01 to 2026-01-31")
    pdf.drawString(72, 700, "Currency COP")
    pdf.drawString(72, 680, "2026-01-05 Grocery Store COP 12,500.00")
    pdf.save()
    return buffer.getvalue()


def synthetic_blank_pdf() -> bytes:
    buffer = BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(width=72, height=72)
    writer.write(buffer)
    return buffer.getvalue()


def upload_pdf(client: TestClient, filename: str, content: bytes) -> str:
    response = client.post(
        "/uploads",
        files={"files": (filename, content, "application/pdf")},
    )
    assert response.status_code == 200
    result = response.json()["files"][0]
    assert result["status"] == "accepted"
    return str(result["uploaded_file_id"])


def test_inspects_and_extracts_text_pdf(upload_client: TestClient) -> None:
    uploaded_file_id = upload_pdf(upload_client, "statement.pdf", synthetic_text_pdf())

    response = upload_client.get(f"/uploads/{uploaded_file_id}/inspection")

    assert response.status_code == 200
    payload = response.json()
    assert payload["parser_adapter"] == "generic_pdf"
    assert payload["page_count"] == 1
    assert payload["selectable_text"] is True
    assert payload["ocr_likely_required"] is False
    assert payload["probable_currency"] == "COP"
    assert payload["probable_statement_period"] == "2026-01-01 to 2026-01-31"
    assert "Synthetic Bank" in payload["pages"][0]["text"]
    assert payload["pages"][0]["method"] == "embedded_text"
    assert payload["pages"][0]["confidence"] > 0.9


def test_blank_pdf_returns_recoverable_ocr_status(upload_client: TestClient) -> None:
    uploaded_file_id = upload_pdf(upload_client, "blank.pdf", synthetic_blank_pdf())

    response = upload_client.get(f"/uploads/{uploaded_file_id}/inspection")

    assert response.status_code == 200
    payload = response.json()
    assert payload["page_count"] == 1
    assert payload["selectable_text"] is False
    assert payload["ocr_likely_required"] is True
    assert payload["pages"][0]["requires_review"] is True
    assert payload["pages"][0]["method"] in {"ocr_required", "ocr_unavailable"}
    assert payload["pages"][0]["text"] == ""


def test_inspection_missing_upload_returns_404(upload_client: TestClient) -> None:
    response = upload_client.get("/uploads/not-found/inspection")

    assert response.status_code == 404
    assert response.json()["error"]["message"] == "Uploaded file was not found."
