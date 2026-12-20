import re
from dataclasses import dataclass
from pathlib import Path
from shutil import which

from pypdf import PdfReader

CURRENCY_PATTERNS = {
    "COP": re.compile(r"\bCOP\b|\$\s?\d{1,3}(?:[.,]\d{3})+", re.I),
    "USD": re.compile(r"\bUSD\b|US\$", re.I),
    "EUR": re.compile(r"\bEUR\b|€", re.I),
}
DATE_PATTERN = re.compile(r"\b(?:\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\d{4}[/-]\d{1,2}[/-]\d{1,2})\b")
BANK_KEYWORDS = {
    "bancolombia": "Bancolombia",
    "davivienda": "Davivienda",
    "bbva": "BBVA",
    "scotiabank": "Scotiabank",
}
RAPPI_ACCOUNT_BANK = "RappiPay"
RAPPI_ACCOUNT_HEADING = re.compile(r"^\s*Extracto de tu RappiCuenta\s*$", re.I | re.M)


@dataclass(frozen=True)
class PageExtraction:
    page_number: int
    method: str
    text: str
    confidence: float
    requires_review: bool


@dataclass(frozen=True)
class DocumentInspection:
    page_count: int
    selectable_text: bool
    image_based: bool
    ocr_likely_required: bool
    ocr_available: bool
    probable_statement_period: str | None
    probable_currency: str | None
    probable_bank_identifier: str | None
    extraction_confidence: float
    pages: list[PageExtraction]


def detect_currency(text: str) -> str | None:
    for currency, pattern in CURRENCY_PATTERNS.items():
        if pattern.search(text):
            return currency
    return None


def detect_statement_period(text: str) -> str | None:
    dates = DATE_PATTERN.findall(text)
    if len(dates) >= 2:
        return f"{dates[0]} to {dates[1]}"
    return dates[0] if dates else None


def detect_bank_identifier(text: str) -> str | None:
    if RAPPI_ACCOUNT_HEADING.search(text):
        return RAPPI_ACCOUNT_BANK
    normalized = text.lower()
    for keyword, bank_name in BANK_KEYWORDS.items():
        if keyword in normalized:
            return bank_name
    return None


def page_has_images(page: object) -> bool:
    images = getattr(page, "images", None)
    try:
        return bool(images)
    except TypeError:
        return False


def inspect_document(path: Path) -> DocumentInspection:
    reader = PdfReader(path)
    ocr_available = which("tesseract") is not None
    pages: list[PageExtraction] = []
    image_pages = 0

    for index, page in enumerate(reader.pages, start=1):
        raw_text = page.extract_text() or ""
        text = raw_text.strip()
        has_images = page_has_images(page)
        if has_images:
            image_pages += 1
        if text:
            method = "embedded_text"
            confidence = 0.95
            requires_review = False
        else:
            method = "ocr_required" if ocr_available else "ocr_unavailable"
            confidence = 0.0
            requires_review = True
        pages.append(
            PageExtraction(
                page_number=index,
                method=method,
                text=text,
                confidence=confidence,
                requires_review=requires_review,
            )
        )

    combined_text = "\n".join(page.text for page in pages)
    bank_identifier = detect_bank_identifier(combined_text)
    text_pages = [page for page in pages if page.text]
    page_count = len(pages)
    ocr_likely_required = len(text_pages) < page_count
    extraction_confidence = (
        sum(page.confidence for page in pages) / page_count if page_count else 0.0
    )

    return DocumentInspection(
        page_count=page_count,
        selectable_text=bool(text_pages),
        image_based=image_pages > 0 or ocr_likely_required,
        ocr_likely_required=ocr_likely_required,
        ocr_available=ocr_available,
        probable_statement_period=detect_statement_period(combined_text),
        probable_currency="COP"
        if bank_identifier == RAPPI_ACCOUNT_BANK
        else detect_currency(combined_text),
        probable_bank_identifier=bank_identifier,
        extraction_confidence=round(extraction_confidence, 4),
        pages=pages,
    )
