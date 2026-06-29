"""Portable export endpoints."""

from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from bank_analyzer_backend.config import Settings, get_settings
from bank_analyzer_backend.database import get_db_session
from bank_analyzer_backend.export_service import (
    ExportFilters,
    build_report_html,
    build_report_xlsx,
    build_transactions_csv,
    load_export_data,
)

router = APIRouter(prefix="/exports", tags=["exports"])


def _export_filters(
    statement_id: str | None,
    account_id: str | None,
    date_from: date | None,
    date_to: date | None,
) -> ExportFilters:
    return ExportFilters(
        statement_id=statement_id,
        account_id=account_id,
        date_from=date_from,
        date_to=date_to,
    )


@router.get("/transactions.csv")
def export_transactions_csv(
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    statement_id: str | None = None,
    account_id: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> Response:
    """Export filtered active/split transactions as CSV."""
    data = load_export_data(
        session,
        settings,
        _export_filters(statement_id, account_id, date_from, date_to),
    )
    return Response(
        content=build_transactions_csv(data),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="transactions.csv"'},
    )


@router.get("/report.xlsx")
def export_report_xlsx(
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    statement_id: str | None = None,
    account_id: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> Response:
    """Export a filtered workbook with summary, transactions, recommendations, and validation."""
    data = load_export_data(
        session,
        settings,
        _export_filters(statement_id, account_id, date_from, date_to),
    )
    return Response(
        content=build_report_xlsx(data),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="bank-analysis-report.xlsx"'},
    )


@router.get("/report.html")
def export_report_html(
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    statement_id: str | None = None,
    account_id: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> Response:
    """Export a standalone local HTML report with embedded CSS, JS, and chart data."""
    data = load_export_data(
        session,
        settings,
        _export_filters(statement_id, account_id, date_from, date_to),
    )
    return Response(
        content=build_report_html(data),
        media_type="text/html; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="bank-analysis-report.html"'},
    )
