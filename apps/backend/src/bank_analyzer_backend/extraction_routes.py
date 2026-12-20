from dataclasses import asdict
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from bank_analyzer_backend.config import get_settings
from bank_analyzer_backend.database import get_db_session
from bank_analyzer_backend.document_analysis import DocumentInspection
from bank_analyzer_backend.models import UploadedFile
from bank_analyzer_backend.parser_adapters import generic_parser_adapter
from bank_analyzer_backend.upload_service import cached_upload_result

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

    cached = cached_upload_result(session, uploaded.id)
    if cached is not None:
        return DocumentInspectionResponse.model_validate(cached["inspection"])
    return inspection_response(
        uploaded.id, generic_parser_adapter.inspect(stored_pdf_path(uploaded))
    )


def inspection_response(file_id: str, inspection: DocumentInspection) -> DocumentInspectionResponse:
    return DocumentInspectionResponse.model_validate(
        {
            "uploaded_file_id": file_id,
            "parser_adapter": generic_parser_adapter.name,
            **asdict(inspection),
        }
    )
