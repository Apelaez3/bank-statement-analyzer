from pathlib import Path
from typing import Protocol

from bank_analyzer_backend.document_analysis import DocumentInspection, inspect_document


class ParserAdapter(Protocol):
    name: str

    def inspect(self, path: Path) -> DocumentInspection:
        """Inspect a PDF and return extraction metadata without inventing data."""


class GenericPdfParserAdapter:
    name = "generic_pdf"

    def inspect(self, path: Path) -> DocumentInspection:
        return inspect_document(path)


generic_parser_adapter = GenericPdfParserAdapter()
