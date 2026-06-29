from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from bank_analyzer_backend.config import get_settings
from bank_analyzer_backend.database import get_db_session
from bank_analyzer_backend.models import UploadedFile
from bank_analyzer_backend.parser_adapters import generic_parser_adapter

router = APIRouter(prefix="/uploads", tags=["extraction"])


class PageExtractionResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    page_number: int
    method: str
    text: str
    confidence: float
    requires_review: bool


class DocumentInspectionResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    uploaded_file_id: str
    parser_adapter: str
    page_count: int
    selectable_text: bool
    image_based: bool
    ocr_likely_required: bool
    ocr_available: bool
    probable_statement_period: str | None
    probable_currency: str | None
    probable_bank_identifier: str | None
    extraction_confidence: float
    pages: list[PageExtractionResponse]


def stored_pdf_path(uploaded_file: UploadedFile) -> Path:
    settings = get_settings()
    path = settings.upload_dir / Path(uploaded_file.stored_filename).name
    if not path.exists():
        raise HTTPException(status_code=404, detail="Stored PDF file was not found.")
    return path


@router.get("/{uploaded_file_id}/inspection", response_model=DocumentInspectionResponse)
def inspect_uploaded_pdf(
    uploaded_file_id: str,
    session: Annotated[Session, Depends(get_db_session)],
) -> DocumentInspectionResponse:
    uploaded = session.get(UploadedFile, uploaded_file_id)
    if uploaded is None:
        raise HTTPException(status_code=404, detail="Uploaded file was not found.")

    inspection = generic_parser_adapter.inspect(stored_pdf_path(uploaded))
    return DocumentInspectionResponse(
        uploaded_file_id=uploaded.id,
        parser_adapter=generic_parser_adapter.name,
        page_count=inspection.page_count,
        selectable_text=inspection.selectable_text,
        image_based=inspection.image_based,
        ocr_likely_required=inspection.ocr_likely_required,
        ocr_available=inspection.ocr_available,
        probable_statement_period=inspection.probable_statement_period,
        probable_currency=inspection.probable_currency,
        probable_bank_identifier=inspection.probable_bank_identifier,
        extraction_confidence=inspection.extraction_confidence,
        pages=[
            PageExtractionResponse(
                page_number=page.page_number,
                method=page.method,
                text=page.text,
                confidence=page.confidence,
                requires_review=page.requires_review,
            )
            for page in inspection.pages
        ],
    )
