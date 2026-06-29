from io import BytesIO
from pathlib import Path

from fastapi.testclient import TestClient
from pypdf import PdfWriter


def synthetic_pdf(encrypted: bool = False) -> bytes:
    buffer = BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(width=72, height=72)
    if encrypted:
        writer.encrypt("synthetic-password")
    writer.write(buffer)
    return buffer.getvalue()


def test_upload_valid_pdf_and_status(upload_client: TestClient) -> None:
    response = upload_client.post(
        "/uploads",
        files={"files": ("statement.pdf", synthetic_pdf(), "application/pdf")},
    )

    assert response.status_code == 200
    file_result = response.json()["files"][0]
    assert file_result["status"] == "accepted"
    assert file_result["uploaded_file_id"]
    assert file_result["processing_job_id"]

    status_response = upload_client.get(
        f"/uploads/{file_result['uploaded_file_id']}/status"
    )

    assert status_response.status_code == 200
    assert status_response.json()["job_status"] == "queued"


def test_upload_rejects_invalid_type(upload_client: TestClient) -> None:
    response = upload_client.post(
        "/uploads",
        files={"files": ("statement.txt", b"not a pdf", "text/plain")},
    )

    assert response.status_code == 200
    file_result = response.json()["files"][0]
    assert file_result["status"] == "rejected"
    assert file_result["error_code"] == "invalid_mime_type"


def test_upload_rejects_corrupted_pdf_and_removes_temp_file(
    upload_client: TestClient,
    tmp_path: Path,
) -> None:
    response = upload_client.post(
        "/uploads",
        files={"files": ("statement.pdf", b"%PDF-1.4 corrupted", "application/pdf")},
    )

    assert response.status_code == 200
    file_result = response.json()["files"][0]
    assert file_result["status"] == "rejected"
    assert file_result["error_code"] == "corrupted_pdf"
    assert list((tmp_path / "uploads").glob("*.tmp")) == []


def test_upload_rejects_password_protected_pdf(upload_client: TestClient) -> None:
    response = upload_client.post(
        "/uploads",
        files={
            "files": ("locked.pdf", synthetic_pdf(encrypted=True), "application/pdf")
        },
    )

    assert response.status_code == 200
    file_result = response.json()["files"][0]
    assert file_result["status"] == "rejected"
    assert file_result["error_code"] == "password_protected_pdf"


def test_upload_detects_duplicate_pdf(upload_client: TestClient) -> None:
    pdf = synthetic_pdf()
    first = upload_client.post(
        "/uploads",
        files={"files": ("statement.pdf", pdf, "application/pdf")},
    )
    second = upload_client.post(
        "/uploads",
        files={"files": ("statement-copy.pdf", pdf, "application/pdf")},
    )

    first_result = first.json()["files"][0]
    second_result = second.json()["files"][0]
    assert first_result["status"] == "accepted"
    assert second_result["status"] == "duplicate"
    assert second_result["uploaded_file_id"] == first_result["uploaded_file_id"]
    assert second_result["processing_job_id"] is None
