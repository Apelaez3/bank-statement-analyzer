"""Recommendation API routes."""

from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from bank_analyzer_backend.config import Settings, get_settings
from bank_analyzer_backend.database import get_db_session
from bank_analyzer_backend.recommendations import generate_recommendations

router = APIRouter(prefix="/recommendations", tags=["recommendations"])


class RecommendationResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    rule_id: str
    priority: str
    title: str
    explanation: str
    supporting_calculation: str
    values: dict[str, str]
    source_period: str
    suggested_action: str
    disclaimer_category: str


@router.get("", response_model=list[RecommendationResponse])
def list_recommendations(
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    statement_id: str | None = None,
    account_id: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> list[RecommendationResponse]:
    """Generate deterministic local recommendations for filtered data."""
    recommendations = generate_recommendations(
        session,
        settings,
        statement_id=statement_id,
        account_id=account_id,
        date_from=date_from,
        date_to=date_to,
    )
    return [
        RecommendationResponse(
            rule_id=rec.rule_id,
            priority=rec.priority,
            title=rec.title,
            explanation=rec.explanation,
            supporting_calculation=rec.supporting_calculation,
            values=rec.values,
            source_period=rec.source_period,
            suggested_action=rec.suggested_action,
            disclaimer_category=rec.disclaimer_category,
        )
        for rec in recommendations
    ]
