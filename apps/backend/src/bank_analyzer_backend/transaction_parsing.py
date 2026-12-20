import re
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from bank_analyzer_backend.document_analysis import RAPPI_ACCOUNT_BANK, DocumentInspection

DATE_TOKEN = r"(?:\d{4}[/-]\d{1,2}[/-]\d{1,2}|\d{1,2}[/-]\d{1,2}[/-]\d{2,4})"
DATE_PREFIX = re.compile(
    rf"^\s*(?P<date>{DATE_TOKEN})(?:\s+(?P<posting>{DATE_TOKEN}))?\s+(?P<body>.+)$"
)
DATE_IN_LINE = re.compile(rf"^\s*(?P<prefix>.+?)\s+(?P<date>{DATE_TOKEN})\s+(?P<body>.+)$")
AMOUNT_PATTERN = re.compile(
    r"(?<![A-Za-z0-9])"
    r"(?P<amount>\(?[-+]?\$?\s*(?:\d{1,3}(?:[.,]\d{3})+|\d+)(?:[.,]\d{2})?\)?)"
    r"(?![A-Za-z0-9])"
)
REFERENCE_PATTERN = re.compile(r"\b(?:REF|REFERENCE|AUTH|ID)[:#\s]+(?P<ref>[A-Z0-9-]+)\b", re.I)
TRAILING_REFERENCE_PATTERN = re.compile(r"^(?P<description>.*?)(?P<ref>[A-Z]\d{4,})$")
CURRENCY_PATTERN = re.compile(r"\b(?P<currency>COP|USD|EUR)\b|US\$|€|\$", re.I)
RAPPI_MONTHS = {
    "ene": 1,
    "feb": 2,
    "mar": 3,
    "abr": 4,
    "may": 5,
    "jun": 6,
    "jul": 7,
    "ago": 8,
    "sep": 9,
    "sept": 9,
    "oct": 10,
    "nov": 11,
    "dic": 12,
}
RAPPI_ROW = re.compile(
    r"(?P<day>\d{1,2})\s+(?P<month>[a-z]{3,4})\.?\s+(?P<year>\d{4})\s+"
    r"(?P<description>.+?)\s+(?P<amount>[+-]\$\s*(?:\d{1,3}(?:,\d{3})+|\d+)\.\d{2})",
    re.I,
)


@dataclass(frozen=True)
class ParsedTransaction:
    transaction_date: date | None
    posting_date: date | None
    description: str
    debit: Decimal | None
    credit: Decimal | None
    amount: Decimal | None
    running_balance: Decimal | None
    reference: str | None
    currency: str | None
    source_page: int
    confidence: float
    raw_line: str
    duplicate_candidate: bool
    pending: bool
    reversed: bool
    requires_review: bool


def parse_date(value: str) -> date | None:
    formats = ("%Y-%m-%d", "%Y/%m/%d", "%d/%m/%Y", "%d-%m-%Y", "%m/%d/%Y", "%m-%d-%Y")
    for fmt in formats:
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            continue
    if re.fullmatch(r"\d{1,2}[/-]\d{1,2}[/-]\d{2}", value):
        separator = "/" if "/" in value else "-"
        day, month, year = value.split(separator)
        try:
            return date(2000 + int(year), int(month), int(day))
        except ValueError:
            return None
    return None


def normalize_amount(value: str) -> Decimal | None:
    cleaned = value.strip()
    negative = cleaned.startswith("-") or (cleaned.startswith("(") and cleaned.endswith(")"))
    cleaned = cleaned.strip("()+").replace("$", "").replace(" ", "")
    cleaned = cleaned.lstrip("-")
    if "," in cleaned and "." in cleaned:
        decimal_separator = "," if cleaned.rfind(",") > cleaned.rfind(".") else "."
    elif "," in cleaned:
        parts = cleaned.split(",")
        decimal_separator = "," if len(parts[-1]) == 2 else "."
    else:
        decimal_separator = "."
    thousands_separator = "." if decimal_separator == "," else ","
    cleaned = cleaned.replace(thousands_separator, "")
    if decimal_separator == ",":
        cleaned = cleaned.replace(",", ".")
    try:
        amount = Decimal(cleaned)
    except InvalidOperation:
        return None
    return -amount if negative else amount


def is_noise_line(line: str) -> bool:
    normalized = line.strip().lower()
    if not normalized:
        return True
    # English table headers
    if "date" in normalized and any(
        word in normalized for word in ("description", "debit", "credit")
    ):
        return True
    # Bancolombia page headers/footers
    if "movimientos" in normalized and ("antes de" in normalized or "valor" in normalized):
        return True
    if "número de" in normalized and "autorización" in normalized:
        return True
    if "fechafecha" in normalized or "valorvalor" in normalized:
        return True
    if "movimientomovimiento" in normalized:
        return True
    if "cuotascuotas" in normalized or "abonocouta" in normalized:
        return True
    if "interés" in normalized and "mensual" in normalized and "anual" in normalized:
        return True
    if "saldosaldo" in normalized or "pendientependiente" in normalized:
        return True
    # DCF disclaimer footer
    if "dcf:" in normalized and "bancolombia" in normalized:
        return True
    if "defensor@bancolombia" in normalized:
        return True
    return False


def _is_continuation_noise(line: str) -> bool:
    """Detect text that should not be appended to a transaction line."""
    lowered = line.lower()
    # Bancolombia page headers that appear mid-stream
    if "movimientos antes de" in lowered:
        return True
    if "dcf:" in lowered and "bancolombia" in lowered:
        return True
    if "defensor@bancolombia" in lowered:
        return True
    if "defensor-financiero" in lowered:
        return True
    # Repeated word patterns indicating corrupted PDF text layer
    if re.search(r"(\w{4,})\1{2,}", lowered):
        return True
    # Repeated phrases with spaces (PDF text duplication artifact)
    if re.search(r"((?:\w+\s+){1,3})\1", lowered):
        return True
    # Spanish statement header fragments
    if "número de" in lowered and "autorización" in lowered:
        return True
    if "interés" in lowered and ("mensual" in lowered or "anual" in lowered):
        return True
    if "couta" in lowered and "abono" in lowered:
        return True
    if "saldo" in lowered and "pendiente" in lowered:
        return True
    return False


def iter_transaction_lines(inspection: DocumentInspection) -> list[tuple[int, str]]:
    results: list[tuple[int, str]] = []
    current_page = 0
    current_line: str | None = None
    for page in inspection.pages:
        for raw in page.text.splitlines():
            line = " ".join(raw.split())
            if is_noise_line(line):
                continue
            if DATE_PREFIX.match(line) or DATE_IN_LINE.match(line):
                if current_line is not None:
                    results.append((current_page, current_line))
                current_page = page.page_number
                current_line = line
            elif current_line is not None and line:
                # Don't append if it looks like noise starting mid-line
                if _is_continuation_noise(line):
                    continue
                current_line = f"{current_line} {line}"
        if current_line is not None:
            results.append((current_page, current_line))
            current_line = None
    return results


def detect_currency(value: str) -> str | None:
    match = CURRENCY_PATTERN.search(value)
    if match is None:
        return None
    currency = match.groupdict().get("currency")
    if currency:
        return currency.upper()
    token = match.group(0)
    if token == "€":
        return "EUR"
    return "USD" if token.upper() == "US$" else None


def strip_known_tokens(value: str, amount_tokens: list[str]) -> str:
    description = REFERENCE_PATTERN.sub("", value)
    description = CURRENCY_PATTERN.sub("", description)
    for token in amount_tokens:
        description = description.replace(token, " ", 1)
    # Remove installment patterns like "1/1", "1/36"
    description = re.sub(r"\b\d{1,2}/\d{1,2}\b", " ", description)
    # Remove percentage patterns like "0,0000 %", "2,1285 %", "28,7548 %"
    description = re.sub(r"\d+[.,]\d+\s*%", " ", description)
    # Remove standalone percentages and "%" symbols
    description = re.sub(r"\s%\s", " ", description)
    # Remove "VR MONEDA ORIG" + trailing value and country code (Bancolombia forex)
    description = re.sub(r"\bVR MONEDA ORIG\b.*$", " ", description, flags=re.I)
    # Remove DCF disclaimer text
    description = re.sub(r"\bDCF:.*$", " ", description, flags=re.I)
    # Remove Bancolombia page header noise if it leaked through
    description = re.sub(r"\bMovimientos antes de.*$", " ", description)
    # Remove repeated Spanish header fragments
    description = re.sub(r"\bNúmero de.*$", " ", description, flags=re.I)
    description = re.sub(r"\bInterés%.*$", " ", description, flags=re.I)
    description = re.sub(r"\bFechaFecha.*$", " ", description, flags=re.I)
    description = re.sub(r"\bValorValor.*$", " ", description, flags=re.I)
    # Remove remaining dollar amounts like "$ 0,00" that weren't caught as amount_tokens
    description = re.sub(r"\$\s*[\d.,]+", " ", description)
    # Remove remaining orphan numeric fragments (standalone numbers with dots/commas)
    description = re.sub(r"(?<![A-Za-z])\d{1,3}(?:[.,]\d{3})*(?:[.,]\d{2})?(?![A-Za-z0-9])", " ", description)
    # Remove lone dots, commas, and tiny leftover fragments
    description = re.sub(r"(?<![A-Za-z0-9])[.,]+(?![A-Za-z0-9])", " ", description)
    description = re.sub(
        r"\b(?:DEBIT|CREDIT|CR|DR|BAL|BALANCE|SALDO|CUOTA|ABONO)\b",
        " ",
        description,
        flags=re.I,
    )
    # Clean up leftover slashes and punctuation
    description = re.sub(r"\s*/\s*", " ", description)
    description = re.sub(r"\s*,\s*$", "", description)
    return " ".join(description.split())


def parse_transaction_line(page_number: int, raw_line: str) -> ParsedTransaction | None:
    match = DATE_PREFIX.match(raw_line)
    date_in_line_match = DATE_IN_LINE.match(raw_line) if match is None else None
    if match is None and date_in_line_match is None:
        return None
    is_midline_date = date_in_line_match is not None
    if date_in_line_match is not None:
        transaction_date = parse_date(date_in_line_match.group("date"))
        posting_date = None
        prefix = date_in_line_match.group("prefix")
        body = date_in_line_match.group("body")
    else:
        assert match is not None
        transaction_date = parse_date(match.group("date"))
        posting_token = match.group("posting")
        posting_date = parse_date(posting_token) if posting_token else None
        prefix = ""
        body = match.group("body")
    amount_tokens = [match.group("amount") for match in AMOUNT_PATTERN.finditer(body)]
    amounts = [amount for token in amount_tokens if (amount := normalize_amount(token)) is not None]
    reference_match = REFERENCE_PATTERN.search(body)
    trailing_reference_match = TRAILING_REFERENCE_PATTERN.match(prefix.strip())
    if trailing_reference_match is not None:
        reference = trailing_reference_match.group("ref")
        prefix_description = trailing_reference_match.group("description")
    else:
        reference = reference_match.group("ref") if reference_match else None
        prefix_description = prefix
    description_source = f"{prefix_description} {body}".strip() if is_midline_date else body
    description = strip_known_tokens(description_source, amount_tokens)
    lowered = body.lower()
    pending = "pending" in lowered or "pendiente" in lowered
    reversed_transaction = any(
        word in lowered for word in ("reversal", "reversed", "refund", "abono")
    )

    debit: Decimal | None = None
    credit: Decimal | None = None
    signed_amount: Decimal | None = None
    running_balance: Decimal | None = None
    if amounts:
        if is_midline_date:
            signed_amount = amounts[0]
            running_balance = amounts[-1] if len(amounts) > 1 else None
        elif len(amounts) >= 2 and re.search(r"\b(?:bal|balance)\b", body, re.I):
            running_balance = amounts[-1]
            signed_amount = amounts[-2]
        else:
            signed_amount = amounts[-1]
        if is_midline_date and signed_amount is not None and signed_amount >= 0:
            debit = abs(signed_amount)
        elif signed_amount is not None and signed_amount < 0:
            credit = abs(signed_amount)
        elif re.search(r"\b(?:credit|cr|deposit|payroll|abono)\b", body, re.I) or (
            signed_amount is not None and signed_amount > 0 and "debit" not in lowered
        ):
            credit = abs(signed_amount) if signed_amount is not None else None
        elif signed_amount is not None:
            debit = abs(signed_amount)
            signed_amount = -abs(signed_amount)

    requires_review = (
        transaction_date is None
        or signed_amount is None
        or not description
        or pending
        or reversed_transaction
    )
    confidence = 0.45 if requires_review else 0.9
    if not requires_review and (pending or reversed_transaction):
        confidence = 0.7

    return ParsedTransaction(
        transaction_date=transaction_date,
        posting_date=posting_date,
        description=description,
        debit=debit,
        credit=credit,
        amount=signed_amount,
        running_balance=running_balance,
        reference=reference,
        currency=detect_currency(body),
        source_page=page_number,
        confidence=confidence,
        raw_line=raw_line,
        duplicate_candidate=False,
        pending=pending,
        reversed=reversed_transaction,
        requires_review=requires_review,
    )


def parse_rappi_rows(inspection: DocumentInspection) -> list[ParsedTransaction]:
    transactions: list[ParsedTransaction] = []
    for page in inspection.pages:
        for raw in page.text.splitlines():
            line = " ".join(raw.split())
            match = RAPPI_ROW.fullmatch(line)
            if match is None:
                continue
            month = RAPPI_MONTHS.get(match["month"].lower())
            amount = normalize_amount(match["amount"])
            if month is None or amount is None:
                continue
            try:
                transaction_date = date(int(match["year"]), month, int(match["day"]))
            except ValueError:
                continue
            transactions.append(
                ParsedTransaction(
                    transaction_date=transaction_date,
                    posting_date=None,
                    description=match["description"],
                    debit=-amount if amount < 0 else None,
                    credit=amount if amount > 0 else None,
                    amount=amount,
                    running_balance=None,
                    reference=None,
                    currency="COP",
                    source_page=page.page_number,
                    confidence=0.9,
                    raw_line=line,
                    duplicate_candidate=False,
                    pending=False,
                    reversed=False,
                    requires_review=False,
                )
            )
    return transactions


def parse_transactions(inspection: DocumentInspection) -> list[ParsedTransaction]:
    if inspection.probable_bank_identifier == RAPPI_ACCOUNT_BANK:
        transactions = parse_rappi_rows(inspection)
    else:
        transactions = [
            parsed
            for page_number, line in iter_transaction_lines(inspection)
            if (parsed := parse_transaction_line(page_number, line)) is not None
        ]
    seen: set[tuple[date | None, str, Decimal | None]] = set()
    flagged: list[ParsedTransaction] = []
    for transaction in transactions:
        key = (transaction.transaction_date, transaction.description.lower(), transaction.amount)
        duplicate = key in seen
        seen.add(key)
        flagged.append(
            ParsedTransaction(
                transaction_date=transaction.transaction_date,
                posting_date=transaction.posting_date,
                description=transaction.description,
                debit=transaction.debit,
                credit=transaction.credit,
                amount=transaction.amount,
                running_balance=transaction.running_balance,
                reference=transaction.reference,
                currency=transaction.currency,
                source_page=transaction.source_page,
                confidence=min(transaction.confidence, 0.6)
                if duplicate
                else transaction.confidence,
                raw_line=transaction.raw_line,
                duplicate_candidate=duplicate,
                pending=transaction.pending,
                reversed=transaction.reversed,
                requires_review=transaction.requires_review or duplicate,
            )
        )
    return flagged
