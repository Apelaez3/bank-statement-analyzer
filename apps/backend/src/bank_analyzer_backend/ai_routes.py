"""AI layer API routes."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, field_serializer
from sqlalchemy.orm import Session

from bank_analyzer_backend.database import get_db_session
from bank_analyzer_backend.services.ai import AiService, get_ai_service
from bank_analyzer_backend.services.ai.aggregation import AiFilters
from bank_analyzer_backend.services.ai.provider import AiProviderError

router = APIRouter(prefix="/ai", tags=["ai"])


class ClassificationRequest(BaseModel):
    model_config = ConfigDict(frozen=True)

    statement_id: str | None = None
    account_id: str | None = None
    date_from: date | None = None
    date_to: date | None = None
    batch_size: int = 20


class ClassificationItemResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    normalized_merchant: str
    merchant: str
    category: str
    subcategory: str | None
    confidence: Decimal
    ai_provider: str
    ai_model: str
    ai_version: str
    prompt_version: str
    cached: bool

    @field_serializer("confidence")
    def serialize_decimal(self, value: Decimal) -> str:
        return str(value)


class ClassificationRunResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    total_transactions: int
    unique_merchants: int
    cached_merchants: int
    ai_requests: int
    classifications: list[ClassificationItemResponse]


class MonthlyRequest(BaseModel):
    model_config = ConfigDict(frozen=True)

    year: int
    month: int
    account_id: str | None = None


class ChatRequest(BaseModel):
    model_config = ConfigDict(frozen=True)

    question: str
    statement_id: str | None = None
    account_id: str | None = None
    date_from: date | None = None
    date_to: date | None = None


class AiFilterRequest(BaseModel):
    model_config = ConfigDict(frozen=True)

    statement_id: str | None = None
    account_id: str | None = None
    date_from: date | None = None
    date_to: date | None = None


class AiJsonResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    result: dict[str, Any]


@router.post("/classify-transactions", response_model=ClassificationRunResponse)
def classify_transactions(
    request: ClassificationRequest,
    session: Annotated[Session, Depends(get_db_session)],
    ai_service: Annotated[AiService, Depends(get_ai_service)],
) -> ClassificationRunResponse:
    """Classify unique merchants from structured transactions and cache results."""
    try:
        run = ai_service.classify_transactions(
            session,
            filters=AiFilters(
                statement_id=request.statement_id,
                account_id=request.account_id,
                date_from=request.date_from,
                date_to=request.date_to,
            ),
            batch_size=request.batch_size,
        )
    except AiProviderError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return ClassificationRunResponse(
        total_transactions=run.total_transactions,
        unique_merchants=run.unique_merchants,
        cached_merchants=run.cached_merchants,
        ai_requests=run.ai_requests,
        classifications=[
            ClassificationItemResponse(
                normalized_merchant=item.normalized_merchant,
                merchant=item.merchant,
                category=item.category,
                subcategory=item.subcategory,
                confidence=item.confidence,
                ai_provider=item.ai_provider,
                ai_model=item.ai_model,
                ai_version=item.ai_version,
                prompt_version=item.prompt_version,
                cached=item.cached,
            )
            for item in run.classifications
        ],
    )


@router.post("/insights/monthly", response_model=AiJsonResponse)
def monthly_insights(
    request: MonthlyRequest,
    session: Annotated[Session, Depends(get_db_session)],
    ai_service: Annotated[AiService, Depends(get_ai_service)],
) -> AiJsonResponse:
    _validate_month(request.month)
    try:
        result = ai_service.monthly_insights(
            session,
            year=request.year,
            month=request.month,
            account_id=request.account_id,
        )
    except AiProviderError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return AiJsonResponse(result=result)


@router.post("/chat", response_model=AiJsonResponse)
def financial_chat(
    request: ChatRequest,
    session: Annotated[Session, Depends(get_db_session)],
    ai_service: Annotated[AiService, Depends(get_ai_service)],
) -> AiJsonResponse:
    if not request.question.strip():
        raise HTTPException(status_code=422, detail="question cannot be empty.")
    try:
        result = ai_service.chat(
            session,
            question=request.question,
            filters=AiFilters(
                statement_id=request.statement_id,
                account_id=request.account_id,
                date_from=request.date_from,
                date_to=request.date_to,
            ),
        )
    except AiProviderError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return AiJsonResponse(result=result)


@router.post("/recommendations", response_model=AiJsonResponse)
def smart_recommendations(
    request: AiFilterRequest,
    session: Annotated[Session, Depends(get_db_session)],
    ai_service: Annotated[AiService, Depends(get_ai_service)],
) -> AiJsonResponse:
    """Generate AI recommendations only when explicitly requested."""
    try:
        result = ai_service.smart_recommendations(
            session,
            filters=AiFilters(
                statement_id=request.statement_id,
                account_id=request.account_id,
                date_from=request.date_from,
                date_to=request.date_to,
            ),
        )
    except AiProviderError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return AiJsonResponse(result=result)


@router.post("/reports/monthly.html")
def executive_report_html(
    request: MonthlyRequest,
    session: Annotated[Session, Depends(get_db_session)],
    ai_service: Annotated[AiService, Depends(get_ai_service)],
) -> Response:
    _validate_month(request.month)
    try:
        body = ai_service.executive_report_html(
            session,
            year=request.year,
            month=request.month,
            account_id=request.account_id,
        )
    except AiProviderError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return Response(
        content=body,
        media_type="text/html; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="ai-executive-report.html"'},
    )


def _validate_month(month: int) -> None:
    if month < 1 or month > 12:
        raise HTTPException(status_code=422, detail="month must be between 1 and 12.")
