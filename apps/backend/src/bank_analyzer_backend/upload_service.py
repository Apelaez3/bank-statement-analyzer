from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from shutil import move
from tempfile import NamedTemporaryFile
from typing import Any
from uuid import uuid4

from fastapi import UploadFile
from pypdf import PdfReader
from pypdf.errors import PdfReadError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from bank_analyzer_backend.config import Settings
from bank_analyzer_backend.models import ProcessingJob, UploadedFile

PDF_MIME_TYPES = {"application/pdf"}
STATEMENT_JOB = "statement_processing"


class UploadValidationError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class StoredUpload:
    uploaded_file: UploadedFile
    processing_job: ProcessingJob | None
    duplicate: bool


def cached_upload_result(session: Session, file_id: str) -> dict[str, Any] | None:
    return session.scalar(
        select(ProcessingJob.result).where(
            ProcessingJob.uploaded_file_id == file_id, ProcessingJob.job_type == STATEMENT_JOB
        )
    )


def secure_pdf_filename(original_filename: str) -> str:
    suffix = Path(original_filename).suffix.lower()
    if suffix != ".pdf":
        raise UploadValidationError("invalid_extension", "Only PDF files are supported.")
    return f"{uuid4()}.pdf"


def validate_content_type(content_type: str | None) -> None:
    if content_type not in PDF_MIME_TYPES:
        raise UploadValidationError("invalid_mime_type", "Uploaded file must have PDF MIME type.")


def inspect_pdf(path: Path) -> None:
    if path.stat().st_size == 0:
        raise UploadValidationError("empty_file", "Uploaded PDF is empty.")
    try:
        reader = PdfReader(path)
    except PdfReadError as exc:
        raise UploadValidationError("corrupted_pdf", "Uploaded PDF could not be read.") from exc
    if reader.is_encrypted:
        raise UploadValidationError(
            "password_protected_pdf",
            "Password-protected PDFs are not supported yet.",
        )
    if len(reader.pages) == 0:
        raise UploadValidationError("empty_pdf", "Uploaded PDF does not contain pages.")


def write_temp_upload(
    upload_file: UploadFile,
    upload_dir: Path,
    max_bytes: int,
) -> tuple[Path, str, int]:
    upload_dir.mkdir(parents=True, exist_ok=True)
    digest = sha256()
    size = 0
    with NamedTemporaryFile(delete=False, dir=upload_dir, suffix=".tmp") as temp_file:
        temp_path = Path(temp_file.name)
        while chunk := upload_file.file.read(1024 * 1024):
            size += len(chunk)
            if size > max_bytes:
                temp_file.close()
                temp_path.unlink(missing_ok=True)
                raise UploadValidationError(
                    "file_too_large",
                    "Uploaded PDF exceeds the size limit.",
                )
            digest.update(chunk)
            temp_file.write(chunk)
    return temp_path, digest.hexdigest(), size


def store_pdf_upload(upload_file: UploadFile, settings: Settings, session: Session) -> StoredUpload:
    validate_content_type(upload_file.content_type)
    original_filename = Path(upload_file.filename or "statement.pdf").name
    stored_filename = secure_pdf_filename(original_filename)
    temp_path: Path | None = None
    final_path: Path | None = None
    try:
        temp_path, digest, size = write_temp_upload(
            upload_file,
            settings.upload_dir,
            settings.max_upload_bytes,
        )
        duplicate = session.scalar(select(UploadedFile).where(UploadedFile.sha256 == digest))
        if duplicate is not None:
            return StoredUpload(uploaded_file=duplicate, processing_job=None, duplicate=True)

        inspect_pdf(temp_path)
        final_path = settings.upload_dir / stored_filename
        move(str(temp_path), final_path)
        temp_path = None
        uploaded = UploadedFile(
            original_filename=original_filename,
            stored_filename=stored_filename,
            content_type=upload_file.content_type or "application/pdf",
            sha256=digest,
            size_bytes=size,
            status="stored",
        )
        job = ProcessingJob(
            uploaded_file=uploaded,
            job_type=STATEMENT_JOB,
            status="queued",
        )
        session.add_all([uploaded, job])
        try:
            session.commit()
        except IntegrityError:
            session.rollback()
            duplicate = session.scalar(select(UploadedFile).where(UploadedFile.sha256 == digest))
            if duplicate is None:
                raise
            return StoredUpload(uploaded_file=duplicate, processing_job=None, duplicate=True)
        final_path = None
        return StoredUpload(uploaded_file=uploaded, processing_job=job, duplicate=False)
    except Exception:
        session.rollback()
        raise
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)
        if final_path is not None:
            final_path.unlink(missing_ok=True)
        upload_file.file.seek(0)
