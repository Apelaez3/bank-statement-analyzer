import re
from dataclasses import dataclass
from decimal import Decimal

from bank_analyzer_backend.document_analysis import RAPPI_ACCOUNT_BANK, DocumentInspection
from bank_analyzer_backend.transaction_parsing import ParsedTransaction, normalize_amount

BALANCE_PATTERNS = {
    "opening_balance": re.compile(r"\bopening\s+balance\b\s*(?P<amount>[-($]?\s*[\d.,]+\)?)", re.I),
    "closing_balance": re.compile(r"\bclosing\s+balance\b\s*(?P<amount>[-($]?\s*[\d.,]+\)?)", re.I),
    "total_debit": re.compile(r"\btotal\s+debits?\b\s*(?P<amount>[-($]?\s*[\d.,]+\)?)", re.I),
    "total_credit": re.compile(r"\btotal\s+credits?\b\s*(?P<amount>[-($]?\s*[\d.,]+\)?)", re.I),
}
RAPPI_BALANCE_PATTERNS = {
    "opening_balance": re.compile(
        r"^\s*Saldo anterior\s+(?P<amount>[+-]?\$\s*[\d.,]+)", re.I | re.M
    ),
    "closing_balance": re.compile(
        r"^\s*Saldo (?:final|total)\s+(?P<amount>[+-]?\$\s*[\d.,]+)", re.I | re.M
    ),
}


@dataclass(frozen=True)
class ValidationIssue:
    check_name: str
    severity: str
    status: str
    message: str
    difference_amount: Decimal | None = None


@dataclass(frozen=True)
class ReconciliationSummary:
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
    issues: list[ValidationIssue]


def extract_statement_amounts(inspection: DocumentInspection) -> dict[str, Decimal | None]:
    text = "\n".join(page.text for page in inspection.pages)
    patterns = BALANCE_PATTERNS
    if inspection.probable_bank_identifier == RAPPI_ACCOUNT_BANK:
        patterns = {**patterns, **RAPPI_BALANCE_PATTERNS}
    values: dict[str, Decimal | None] = {}
    for key, pattern in patterns.items():
        match = pattern.search(text)
        values[key] = normalize_amount(match.group("amount")) if match else None
    return values


def reconcile_transactions(
    inspection: DocumentInspection,
    transactions: list[ParsedTransaction],
    tolerance: Decimal = Decimal("0.01"),
) -> ReconciliationSummary:
    statement_amounts = extract_statement_amounts(inspection)
    opening_balance = statement_amounts["opening_balance"]
    closing_balance = statement_amounts["closing_balance"]
    expected_total_debit = statement_amounts["total_debit"]
    expected_total_credit = statement_amounts["total_credit"]
    total_debits = sum(
        (transaction.debit or Decimal("0.00") for transaction in transactions),
        Decimal("0.00"),
    )
    total_credits = sum(
        (transaction.credit or Decimal("0.00") for transaction in transactions),
        Decimal("0.00"),
    )
    review_count = sum(1 for transaction in transactions if transaction.requires_review)
    duplicate_count = sum(1 for transaction in transactions if transaction.duplicate_candidate)
    missing_date_count = sum(
        1 for transaction in transactions if transaction.transaction_date is None
    )
    invalid_amount_count = sum(1 for transaction in transactions if transaction.amount is None)
    low_confidence_count = sum(1 for transaction in transactions if transaction.confidence < 0.8)
    issues: list[ValidationIssue] = []

    expected_closing_balance: Decimal | None = None
    reconciliation_difference: Decimal | None = None
    if opening_balance is not None and closing_balance is not None:
        expected_closing_balance = opening_balance + total_credits - total_debits
        reconciliation_difference = closing_balance - expected_closing_balance
        if abs(reconciliation_difference) > tolerance:
            issues.append(
                ValidationIssue(
                    check_name="closing_balance",
                    severity="warning",
                    status="failed",
                    message=(
                        "Opening balance plus credits minus debits does not match closing balance."
                    ),
                    difference_amount=reconciliation_difference,
                )
            )
    else:
        issues.append(
            ValidationIssue(
                check_name="statement_balances",
                severity="info",
                status="not_available",
                message="Opening and closing balances were not both found in extracted text.",
            )
        )

    if expected_total_debit is not None and abs(expected_total_debit - total_debits) > tolerance:
        issues.append(
            ValidationIssue(
                check_name="total_debits",
                severity="warning",
                status="failed",
                message="Parsed debit total does not match statement debit total.",
                difference_amount=expected_total_debit - total_debits,
            )
        )
    if expected_total_credit is not None and abs(expected_total_credit - total_credits) > tolerance:
        issues.append(
            ValidationIssue(
                check_name="total_credits",
                severity="warning",
                status="failed",
                message="Parsed credit total does not match statement credit total.",
                difference_amount=expected_total_credit - total_credits,
            )
        )

    for previous, current in zip(transactions, transactions[1:], strict=False):
        if (
            previous.running_balance is None
            or current.running_balance is None
            or current.amount is None
        ):
            continue
        expected_balance = previous.running_balance + current.amount
        if abs(expected_balance - current.running_balance) > tolerance:
            issues.append(
                ValidationIssue(
                    check_name="running_balance",
                    severity="warning",
                    status="failed",
                    message="Running balance continuity failed.",
                    difference_amount=current.running_balance - expected_balance,
                )
            )

    if duplicate_count:
        issues.append(
            ValidationIssue(
                check_name="duplicate_transactions",
                severity="warning",
                status="review",
                message="Possible duplicate transactions require review.",
            )
        )
    if missing_date_count or invalid_amount_count or low_confidence_count:
        issues.append(
            ValidationIssue(
                check_name="data_quality",
                severity="warning",
                status="review",
                message=(
                    "Some parsed transactions require review before analytics can be "
                    "treated as verified."
                ),
            )
        )

    verified = not issues
    return ReconciliationSummary(
        opening_balance=opening_balance,
        closing_balance=closing_balance,
        total_debits=total_debits,
        total_credits=total_credits,
        expected_closing_balance=expected_closing_balance,
        reconciliation_difference=reconciliation_difference,
        transaction_count=len(transactions),
        review_count=review_count,
        duplicate_count=duplicate_count,
        missing_date_count=missing_date_count,
        invalid_amount_count=invalid_amount_count,
        low_confidence_count=low_confidence_count,
        verified=verified,
        issues=issues,
    )
