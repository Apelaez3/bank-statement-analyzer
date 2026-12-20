from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, field_serializer
from sqlalchemy.orm import Session

from bank_analyzer_backend.database import get_db_session
from bank_analyzer_backend.extraction_routes import stored_pdf_path
from bank_analyzer_backend.models import UploadedFile
from bank_analyzer_backend.parser_adapters import generic_parser_adapter
from bank_analyzer_backend.reconciliation import (
    ReconciliationSummary,
    ValidationIssue,
    reconcile_transactions,
)
from bank_analyzer_backend.transaction_parsing import parse_transactions
from bank_analyzer_backend.upload_service import cached_upload_result

router = APIRouter(prefix="/uploads", tags=["reconciliation"])


class ValidationIssueResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    check_name: str
    severity: str
    status: str
    message: str
    difference_amount: Decimal | None

    @field_serializer("difference_amount")
    def serialize_decimal(self, value: Decimal | None) -> str | None:
        return str(value) if value is not None else None


class ReconciliationResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    uploaded_file_id: str
    opening_balance: Decimal | None
    closing_balance: Decimal | None
    total_debits: Decimal
    total_credits: Decimal
    expected_closing_balance: Decimal | None
    reconciliation_difference: Decimal | None
    transaction_count: int
    review_count: int
    duplicate_count: int
    missing_date_count: int
    invalid_amount_count: int
    low_confidence_count: int
    verified: bool
    issues: list[ValidationIssueResponse]

    @field_serializer(
        "opening_balance",
        "closing_balance",
        "total_debits",
        "total_credits",
        "expected_closing_balance",
        "reconciliation_difference",
    )
    def serialize_decimal(self, value: Decimal | None) -> str | None:
        return str(value) if value is not None else None


def issue_response(issue: ValidationIssue) -> ValidationIssueResponse:
    return ValidationIssueResponse(
        check_name=issue.check_name,
        severity=issue.severity,
        status=issue.status,
        message=issue.message,
        difference_amount=issue.difference_amount,
    )


@router.get("/{uploaded_file_id}/reconciliation", response_model=ReconciliationResponse)
def reconcile_uploaded_pdf(
    uploaded_file_id: str,
    session: Annotated[Session, Depends(get_db_session)],
) -> ReconciliationResponse:
    uploaded = session.get(UploadedFile, uploaded_file_id)
    if uploaded is None:
        raise HTTPException(status_code=404, detail="Uploaded file was not found.")
    cached = cached_upload_result(session, uploaded.id)
    if cached is not None:
        return ReconciliationResponse.model_validate(cached["reconciliation"])
    inspection = generic_parser_adapter.inspect(stored_pdf_path(uploaded))
    return reconciliation_response(
        uploaded.id, reconcile_transactions(inspection, parse_transactions(inspection))
    )


def reconciliation_response(file_id: str, summary: ReconciliationSummary) -> ReconciliationResponse:
    return ReconciliationResponse(
        uploaded_file_id=file_id,
        opening_balance=summary.opening_balance,
        closing_balance=summary.closing_balance,
        total_debits=summary.total_debits,
        total_credits=summary.total_credits,
        expected_closing_balance=summary.expected_closing_balance,
        reconciliation_difference=summary.reconciliation_difference,
        transaction_count=summary.transaction_count,
        review_count=summary.review_count,
        duplicate_count=summary.duplicate_count,
        missing_date_count=summary.missing_date_count,
        invalid_amount_count=summary.invalid_amount_count,
        low_confidence_count=summary.low_confidence_count,
        verified=summary.verified,
        issues=[issue_response(issue) for issue in summary.issues],
    )
