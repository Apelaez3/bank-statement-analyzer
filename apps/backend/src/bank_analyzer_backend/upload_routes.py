from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from bank_analyzer_backend.config import get_settings
from bank_analyzer_backend.database import get_db_session
from bank_analyzer_backend.models import ProcessingJob, UploadedFile
from bank_analyzer_backend.upload_service import UploadValidationError, store_pdf_upload

router = APIRouter(prefix="/uploads", tags=["uploads"])


@router.post("", response_model=dict[str, list[dict[str, str | int | None | bool]]])
async def upload_pdfs(
    files: Annotated[list[UploadFile], File(description="One or more PDF statements.")],
    session: Annotated[Session, Depends(get_db_session)],
) -> dict[str, list[dict[str, str | int | None | bool]]]:
    settings = get_settings()
    results: list[dict[str, str | int | None | bool]] = []
    for upload_file in files:
        try:
            stored = store_pdf_upload(upload_file, settings, session)
        except UploadValidationError as exc:
            results.append(
                {
                    "original_filename": upload_file.filename or "unknown",
                    "status": "rejected",
                    "error_code": exc.code,
                    "error_message": exc.message,
                    "uploaded_file_id": None,
                    "processing_job_id": None,
                    "duplicate": False,
                }
            )
            continue

        results.append(
            {
                "original_filename": stored.uploaded_file.original_filename,
                "status": "duplicate" if stored.duplicate else "accepted",
                "error_code": None,
                "error_message": None,
                "uploaded_file_id": stored.uploaded_file.id,
                "processing_job_id": stored.processing_job.id if stored.processing_job else None,
                "duplicate": stored.duplicate,
            }
        )
    return {"files": results}


@router.get("/{uploaded_file_id}/status", response_model=dict[str, str | None])
def upload_status(
    uploaded_file_id: str,
    session: Annotated[Session, Depends(get_db_session)],
) -> dict[str, str | None]:
    uploaded = session.get(UploadedFile, uploaded_file_id)
    if uploaded is None:
        raise HTTPException(status_code=404, detail="Uploaded file was not found.")
    job = (
        session.query(ProcessingJob)
        .filter(ProcessingJob.uploaded_file_id == uploaded_file_id)
        .order_by(ProcessingJob.created_at.desc())
        .first()
    )
    return {
        "uploaded_file_id": uploaded.id,
        "file_status": uploaded.status,
        "processing_job_id": job.id if job else None,
        "job_status": job.status if job else None,
    }
