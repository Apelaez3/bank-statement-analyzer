import asyncio
import logging
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException
from sqlalchemy import and_, or_, select, update
from sqlalchemy.orm import Session, sessionmaker

from bank_analyzer_backend.extraction_routes import inspection_response, stored_pdf_path
from bank_analyzer_backend.models import ProcessingJob, UploadedFile
from bank_analyzer_backend.parser_adapters import generic_parser_adapter
from bank_analyzer_backend.reconciliation import reconcile_transactions
from bank_analyzer_backend.reconciliation_routes import reconciliation_response
from bank_analyzer_backend.transaction_parsing import parse_transactions
from bank_analyzer_backend.transaction_routes import persist_statement, preview_response
from bank_analyzer_backend.upload_service import STATEMENT_JOB

logger = logging.getLogger(__name__)
CLAIM_TIMEOUT = timedelta(minutes=5)


def process_next_statement(sessions: sessionmaker[Session]) -> bool:
    now = datetime.now(UTC)
    available = or_(
        ProcessingJob.status == "queued",
        and_(
            ProcessingJob.status == "processing",
            ProcessingJob.started_at < now - CLAIM_TIMEOUT,
        ),
    )
    candidate = (
        select(ProcessingJob.id)
        .where(
            ProcessingJob.job_type == STATEMENT_JOB,
            ProcessingJob.uploaded_file_id.is_not(None),
            available,
        )
        .order_by(ProcessingJob.created_at, ProcessingJob.id)
        .limit(1)
        .scalar_subquery()
    )
    with sessions.begin() as session:
        claim = session.execute(
            update(ProcessingJob)
            .where(ProcessingJob.id == candidate, available)
            .values(status="processing", started_at=now, attempts=ProcessingJob.attempts + 1)
            .returning(ProcessingJob.id, ProcessingJob.uploaded_file_id, ProcessingJob.attempts)
        ).one_or_none()
    if claim is None:
        return False

    job_id, file_id, attempt = claim
    owned_job = (
        ProcessingJob.id == job_id,
        ProcessingJob.status == "processing",
        ProcessingJob.attempts == attempt,
    )
    try:
        if file_id is None:
            raise HTTPException(status_code=404)
        with sessions() as session:
            uploaded = session.get(UploadedFile, file_id)
            if uploaded is None:
                raise HTTPException(status_code=404)
            path = stored_pdf_path(uploaded)

        inspection = generic_parser_adapter.inspect(path)
        parsed = parse_transactions(inspection)
        reconciliation = reconcile_transactions(inspection, parsed)
        result = {
            "inspection": inspection_response(file_id, inspection).model_dump(mode="json"),
            "preview": preview_response(file_id, parsed).model_dump(mode="json"),
            "reconciliation": reconciliation_response(file_id, reconciliation).model_dump(
                mode="json"
            ),
        }

        with sessions.begin() as session:
            # Fence out a stale worker and save the import and its result in the same transaction.
            job = session.scalars(
                update(ProcessingJob)
                .where(*owned_job)
                .values(
                    completed_at=datetime.now(UTC), result=result, transaction_count=len(parsed)
                )
                .returning(ProcessingJob)
            ).one_or_none()
            if job is None:
                return True
            if not parsed:
                job.status = "failed"
                if not inspection.selectable_text:
                    job.error_code = "no_selectable_text"
                    job.error_message = "This PDF needs OCR before transactions can be extracted."
                else:
                    job.error_code = "no_transactions"
                    job.error_message = "No transaction rows matched the current parser."
            else:
                uploaded = session.get(UploadedFile, file_id)
                if uploaded is None:
                    raise HTTPException(status_code=404)
                committed = persist_statement(session, uploaded, inspection, parsed)
                job.statement_id = committed.statement_id
                job.transaction_count = committed.committed_count
                job.status = "completed"
    except Exception as exc:
        if isinstance(exc, (HTTPException, FileNotFoundError)):
            code, message = "file_missing", "The saved PDF could not be found."
        else:
            logger.error("Statement processing failed for job %s (%s)", job_id, type(exc).__name__)
            code, message = (
                "processing_error",
                "The PDF could not be processed. Retry to try again.",
            )
        with sessions.begin() as session:
            session.execute(
                update(ProcessingJob)
                .where(*owned_job)
                .values(
                    status="failed",
                    completed_at=datetime.now(UTC),
                    error_code=code,
                    error_message=message,
                )
            )
    return True


async def run_statement_worker(sessions: sessionmaker[Session], stop: asyncio.Event) -> None:
    while not stop.is_set():
        try:
            if await asyncio.to_thread(process_next_statement, sessions):
                continue
        except Exception:
            logger.error("The statement worker could not update its queue.")

        try:
            await asyncio.wait_for(stop.wait(), timeout=1)
        except TimeoutError:
            continue
