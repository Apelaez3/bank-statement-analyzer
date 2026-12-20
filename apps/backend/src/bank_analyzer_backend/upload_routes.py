from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy import and_, select, update
from sqlalchemy.orm import Session

from bank_analyzer_backend.config import get_settings
from bank_analyzer_backend.database import get_db_session
from bank_analyzer_backend.models import ProcessingJob, UploadedFile
from bank_analyzer_backend.upload_service import (
    STATEMENT_JOB,
    UploadValidationError,
    cached_upload_result,
    store_pdf_upload,
)

router = APIRouter(prefix="/uploads", tags=["uploads"])


class UploadHistoryEntry(BaseModel):
    uploaded_file_id: str
    original_filename: str
    uploaded_at: datetime
    statement_id: str | None
    job_status: str | None
    error_message: str | None
    transaction_count: int | None
    has_details: bool


@router.get("", response_model=list[UploadHistoryEntry])
def list_uploads(session: Annotated[Session, Depends(get_db_session)]) -> list[UploadHistoryEntry]:
    uploads = session.execute(
        select(UploadedFile, ProcessingJob, ProcessingJob.result.is_not(None))
        .outerjoin(
            ProcessingJob,
            and_(
                ProcessingJob.uploaded_file_id == UploadedFile.id,
                ProcessingJob.job_type == STATEMENT_JOB,
            ),
        )
        .order_by(UploadedFile.created_at.desc(), UploadedFile.id.desc())
    )
    return [
        UploadHistoryEntry(
            uploaded_file_id=file.id,
            original_filename=file.original_filename,
            uploaded_at=file.created_at,
            statement_id=file.statement_id,
            job_status="completed" if file.statement_id else job.status if job else None,
            error_message=job.error_message if job and not file.statement_id else None,
            transaction_count=job.transaction_count if job else None,
            has_details=has_details,
        )
        for file, job, has_details in uploads
    ]


@router.get("/{uploaded_file_id}/details")
def upload_details(
    uploaded_file_id: str,
    session: Annotated[Session, Depends(get_db_session)],
) -> dict[str, Any]:
    result = cached_upload_result(session, uploaded_file_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Processing details are not available.")
    return {
        "inspection": {k: v for k, v in result["inspection"].items() if k != "pages"},
        "preview": {**result["preview"], "transactions": result["preview"]["transactions"][:20]},
        "reconciliation": result["reconciliation"],
    }


@router.post("/{uploaded_file_id}/retry", status_code=202)
def retry_upload(
    uploaded_file_id: str,
    session: Annotated[Session, Depends(get_db_session)],
) -> dict[str, str]:
    session.execute(
        update(ProcessingJob)
        .where(
            ProcessingJob.uploaded_file_id == uploaded_file_id,
            ProcessingJob.job_type == STATEMENT_JOB,
            ProcessingJob.status == "failed",
            select(UploadedFile.id)
            .where(UploadedFile.id == uploaded_file_id, UploadedFile.statement_id.is_(None))
            .exists(),
        )
        .values(
            status="queued",
            started_at=None,
            completed_at=None,
            error_code=None,
            error_message=None,
            transaction_count=None,
            result=None,
        )
    )
    job = session.scalar(
        select(ProcessingJob).where(
            ProcessingJob.uploaded_file_id == uploaded_file_id,
            ProcessingJob.job_type == STATEMENT_JOB,
        )
    )
    if job is None:
        raise HTTPException(status_code=404, detail="Processing job was not found.")
    status = "completed" if job.uploaded_file and job.uploaded_file.statement_id else job.status
    session.commit()
    return {"job_status": status}


@router.post("", response_model=dict[str, list[dict[str, str | int | None | bool]]])
def upload_pdfs(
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
