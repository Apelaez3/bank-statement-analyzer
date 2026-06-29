"""Export builders for CSV, XLSX, and standalone HTML reports."""

from __future__ import annotations

import csv
import html
import io
import json
import re
import zipfile
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Any
from xml.sax.saxutils import escape as xml_escape

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from bank_analyzer_backend.analytics import AnalyticsSummary, compute_analytics
from bank_analyzer_backend.config import Settings
from bank_analyzer_backend.models import (
    Account,
    Statement,
    Transaction,
    UserCorrection,
    ValidationResult,
)
from bank_analyzer_backend.recommendations import Recommendation, generate_recommendations

TWO_PLACES = Decimal("0.01")
CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


@dataclass(frozen=True)
class ExportFilters:
    statement_id: str | None = None
    account_id: str | None = None
    date_from: date | None = None
    date_to: date | None = None


@dataclass(frozen=True)
class ExportTransaction:
    id: str
    statement_id: str
    account_id: str
    account_label: str
    masked_account_number: str
    transaction_date: date | None
    posting_date: date | None
    description: str
    category_name: str
    debit_amount: Decimal | None
    credit_amount: Decimal | None
    amount: Decimal
    running_balance: Decimal | None
    currency: str
    reference: str
    status: str
    user_confirmed: bool
    user_edit_count: int


@dataclass(frozen=True)
class ExportData:
    filters: ExportFilters
    generated_at: datetime
    analysis_period: str
    accounts: list[str]
    transactions: list[ExportTransaction]
    analytics: AnalyticsSummary
    recommendations: list[Recommendation]
    validations: list[ValidationResult]
    privacy_warning: str


def _money(value: Decimal | None) -> str:
    if value is None:
        return ""
    return str(value.quantize(TWO_PLACES, rounding=ROUND_HALF_UP))


def _text(value: object | None) -> str:
    return "" if value is None else str(value)


def protect_spreadsheet_text(value: object | None) -> str:
    """Prevent spreadsheet formula execution when text exports are opened."""
    text = _text(value)
    if text.startswith(CSV_FORMULA_PREFIXES):
        return f"'{text}"
    return text


def _html(value: object | None) -> str:
    return html.escape(_text(value), quote=True)


def _safe_json(value: Any) -> str:
    return (
        json.dumps(value, ensure_ascii=True)
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
    )


def _mask_account_number(value: str | None) -> str:
    text = _text(value).strip()
    digits = re.sub(r"\D", "", text)
    if not digits:
        return text if "*" in text or text.lower().startswith("ending") else ""
    last4 = digits[-4:]
    return f"ending {last4}"


def _account_label(account: Account) -> str:
    pieces = [account.institution_name]
    if account.account_name:
        pieces.append(account.account_name)
    masked = _mask_account_number(account.masked_account_number)
    if masked:
        pieces.append(masked)
    return " - ".join(protect_spreadsheet_text(piece) for piece in pieces if piece)


def load_export_data(
    session: Session,
    settings: Settings,
    filters: ExportFilters,
) -> ExportData:
    transactions = _load_transactions(session, filters)
    corrections = _load_correction_counts(session, [txn.id for txn in transactions])
    export_transactions = [
        ExportTransaction(
            id=txn.id,
            statement_id=txn.statement_id,
            account_id=txn.account_id,
            account_label=_account_label(txn.account),
            masked_account_number=_mask_account_number(txn.account.masked_account_number),
            transaction_date=txn.transaction_date,
            posting_date=txn.posting_date,
            description=protect_spreadsheet_text(txn.description),
            category_name=protect_spreadsheet_text(
                txn.category.name if txn.category else "Uncategorized"
            ),
            debit_amount=txn.debit_amount,
            credit_amount=txn.credit_amount,
            amount=txn.amount,
            running_balance=txn.running_balance,
            currency=txn.currency,
            reference=protect_spreadsheet_text(txn.reference),
            status=txn.status,
            user_confirmed=txn.user_confirmed,
            user_edit_count=corrections.get(txn.id, 0),
        )
        for txn in transactions
    ]
    analytics = compute_analytics(
        session,
        statement_id=filters.statement_id,
        account_id=filters.account_id,
        date_from=filters.date_from,
        date_to=filters.date_to,
    )
    recommendations = generate_recommendations(
        session,
        settings,
        statement_id=filters.statement_id,
        account_id=filters.account_id,
        date_from=filters.date_from,
        date_to=filters.date_to,
    )
    validations = _load_validations(session, filters, transactions)
    accounts = sorted({_account_label(txn.account) for txn in transactions})
    return ExportData(
        filters=filters,
        generated_at=datetime.now(UTC),
        analysis_period=_analysis_period(transactions, filters),
        accounts=accounts,
        transactions=export_transactions,
        analytics=analytics,
        recommendations=recommendations,
        validations=validations,
        privacy_warning=(
            "This export is a portable local file. Store it securely because it contains "
            "transaction history and financial analysis."
        ),
    )


def _load_transactions(session: Session, filters: ExportFilters) -> list[Transaction]:
    stmt = (
        select(Transaction)
        .options(
            joinedload(Transaction.account),
            joinedload(Transaction.category),
        )
        .where(Transaction.status.in_(["active", "split"]))
    )
    if filters.statement_id:
        stmt = stmt.where(Transaction.statement_id == filters.statement_id)
    if filters.account_id:
        stmt = stmt.where(Transaction.account_id == filters.account_id)
    if filters.date_from:
        stmt = stmt.where(Transaction.transaction_date >= filters.date_from)
    if filters.date_to:
        stmt = stmt.where(Transaction.transaction_date <= filters.date_to)
    stmt = stmt.order_by(Transaction.transaction_date.asc(), Transaction.created_at.asc())
    return list(session.scalars(stmt).all())


def _load_correction_counts(session: Session, transaction_ids: list[str]) -> dict[str, int]:
    if not transaction_ids:
        return {}
    corrections = session.scalars(
        select(UserCorrection).where(UserCorrection.transaction_id.in_(transaction_ids))
    ).all()
    counts: dict[str, int] = {}
    for correction in corrections:
        counts[correction.transaction_id] = counts.get(correction.transaction_id, 0) + 1
    return counts


def _load_validations(
    session: Session,
    filters: ExportFilters,
    transactions: list[Transaction],
) -> list[ValidationResult]:
    statement_ids = {txn.statement_id for txn in transactions}
    if filters.statement_id:
        statement_ids.add(filters.statement_id)
    elif filters.account_id and not statement_ids:
        statement_ids.update(
            session.scalars(
                select(Statement.id).where(Statement.account_id == filters.account_id)
            ).all()
        )
    if not statement_ids:
        return []
    return list(
        session.scalars(
            select(ValidationResult)
            .where(ValidationResult.statement_id.in_(statement_ids))
            .order_by(ValidationResult.severity.desc(), ValidationResult.check_name.asc())
        ).all()
    )


def _analysis_period(transactions: list[Transaction], filters: ExportFilters) -> str:
    dates = [txn.transaction_date for txn in transactions if txn.transaction_date]
    start = filters.date_from or (min(dates) if dates else None)
    end = filters.date_to or (max(dates) if dates else None)
    if start and end:
        return f"{start.isoformat()} to {end.isoformat()}"
    if start:
        return f"from {start.isoformat()}"
    if end:
        return f"through {end.isoformat()}"
    return "all available local data"


def build_transactions_csv(data: ExportData) -> str:
    output = io.StringIO()
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(
        [
            "transaction_date",
            "posting_date",
            "description",
            "category",
            "debit_amount",
            "credit_amount",
            "amount",
            "running_balance",
            "currency",
            "account",
            "masked_account_number",
            "reference",
            "status",
            "user_confirmed",
            "user_edit_count",
        ]
    )
    for txn in data.transactions:
        writer.writerow(
            [
                _text(txn.transaction_date),
                _text(txn.posting_date),
                protect_spreadsheet_text(txn.description),
                protect_spreadsheet_text(txn.category_name),
                _money(txn.debit_amount),
                _money(txn.credit_amount),
                _money(txn.amount),
                _money(txn.running_balance),
                protect_spreadsheet_text(txn.currency),
                protect_spreadsheet_text(txn.account_label),
                protect_spreadsheet_text(txn.masked_account_number),
                protect_spreadsheet_text(txn.reference),
                txn.status,
                "yes" if txn.user_confirmed else "no",
                str(txn.user_edit_count),
            ]
        )
    return output.getvalue()


def build_report_xlsx(data: ExportData) -> bytes:
    sheets = [
        ("Summary", _summary_rows(data)),
        ("Transactions", _transaction_rows(data)),
        ("Recommendations", _recommendation_rows(data)),
        ("Validation", _validation_rows(data)),
    ]
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", _xlsx_content_types(len(sheets)))
        archive.writestr("_rels/.rels", _xlsx_root_rels())
        archive.writestr("xl/workbook.xml", _xlsx_workbook(sheets))
        archive.writestr("xl/_rels/workbook.xml.rels", _xlsx_workbook_rels(sheets))
        archive.writestr("xl/styles.xml", _xlsx_styles())
        for index, (_name, rows) in enumerate(sheets, start=1):
            archive.writestr(f"xl/worksheets/sheet{index}.xml", _xlsx_sheet(rows))
    return output.getvalue()


def _summary_rows(data: ExportData) -> list[list[object | None]]:
    summary = data.analytics
    return [
        ["Report", "Bank Statement Analyzer"],
        ["Generated at", data.generated_at.isoformat()],
        ["Analysis period", data.analysis_period],
        ["Accounts", ", ".join(data.accounts) if data.accounts else "No active transactions"],
        ["Privacy warning", data.privacy_warning],
        [],
        ["Indicator", "Value"],
        ["Total income", _money(summary.total_income)],
        ["Total expenses", _money(summary.total_expenses)],
        ["Net cash flow", _money(summary.net_cash_flow)],
        ["Savings rate", _money(summary.savings_rate)],
        ["Average daily spending", _money(summary.average_daily_spending)],
        ["Transaction count", summary.transaction_count],
        ["Uncategorized count", summary.uncategorized_count],
        ["Low confidence count", summary.low_confidence_count],
    ]


def _transaction_rows(data: ExportData) -> list[list[object | None]]:
    rows: list[list[object | None]] = [
        [
            "Transaction date",
            "Posting date",
            "Description",
            "Category",
            "Debit",
            "Credit",
            "Amount",
            "Running balance",
            "Currency",
            "Account",
            "Masked account",
            "Reference",
            "Status",
            "User confirmed",
            "User edits",
        ]
    ]
    rows.extend(
        [
            txn.transaction_date,
            txn.posting_date,
            txn.description,
            txn.category_name,
            _money(txn.debit_amount),
            _money(txn.credit_amount),
            _money(txn.amount),
            _money(txn.running_balance),
            txn.currency,
            txn.account_label,
            txn.masked_account_number,
            txn.reference,
            txn.status,
            "yes" if txn.user_confirmed else "no",
            txn.user_edit_count,
        ]
        for txn in data.transactions
    )
    return rows


def _recommendation_rows(data: ExportData) -> list[list[object | None]]:
    rows: list[list[object | None]] = [
        [
            "Priority",
            "Rule",
            "Title",
            "Explanation",
            "Supporting calculation",
            "Source period",
            "Suggested action",
            "Disclaimer",
        ]
    ]
    rows.extend(
        [
            rec.priority,
            rec.rule_id,
            rec.title,
            rec.explanation,
            rec.supporting_calculation,
            rec.source_period,
            rec.suggested_action,
            rec.disclaimer_category,
        ]
        for rec in data.recommendations
    )
    return rows


def _validation_rows(data: ExportData) -> list[list[object | None]]:
    rows: list[list[object | None]] = [
        ["Severity", "Status", "Check", "Message", "Difference amount"]
    ]
    rows.extend(
        [
            validation.severity,
            validation.status,
            validation.check_name,
            validation.message,
            _money(validation.difference_amount),
        ]
        for validation in data.validations
    )
    if len(rows) == 1:
        rows.append(["info", "not_run", "validation", "No validation results for this export.", ""])
    return rows


def _xlsx_content_types(sheet_count: int) -> str:
    sheet_overrides = "".join(
        f'<Override PartName="/xl/worksheets/sheet{i}.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        for i in range(1, sheet_count + 1)
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" '
        'ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/styles.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
        f"{sheet_overrides}</Types>"
    )


def _xlsx_root_rels() -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
        'Target="xl/workbook.xml"/></Relationships>'
    )


def _xlsx_workbook(sheets: list[tuple[str, list[list[object | None]]]]) -> str:
    sheet_xml = "".join(
        f'<sheet name="{xml_escape(name)}" sheetId="{index}" r:id="rId{index}"/>'
        for index, (name, _rows) in enumerate(sheets, start=1)
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        f"<sheets>{sheet_xml}</sheets></workbook>"
    )


def _xlsx_workbook_rels(sheets: list[tuple[str, list[list[object | None]]]]) -> str:
    rels = "".join(
        f'<Relationship Id="rId{index}" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
        f'Target="worksheets/sheet{index}.xml"/>'
        for index, _sheet in enumerate(sheets, start=1)
    )
    rels += (
        f'<Relationship Id="rId{len(sheets) + 1}" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" '
        'Target="styles.xml"/>'
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        f"{rels}</Relationships>"
    )


def _xlsx_styles() -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font>'
        '<font><b/><sz val="11"/><name val="Calibri"/></font></fonts>'
        '<fills count="1"><fill><patternFill patternType="none"/></fill></fills>'
        '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
        '<cellStyleXfs count="1">'
        '<xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
        '<cellXfs count="2"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
        '<xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/></cellXfs>'
        "</styleSheet>"
    )


def _xlsx_sheet(rows: list[list[object | None]]) -> str:
    row_xml = []
    for row_index, row in enumerate(rows, start=1):
        cells = []
        for col_index, value in enumerate(row, start=1):
            ref = f"{_column_name(col_index)}{row_index}"
            style = ' s="1"' if row_index == 1 or (col_index == 1 and row_index <= 5) else ""
            cells.append(_xlsx_cell(ref, value, style))
        row_xml.append(f'<row r="{row_index}">{"".join(cells)}</row>')
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<sheetViews><sheetView workbookViewId="0"/></sheetViews>'
        f"<sheetData>{''.join(row_xml)}</sheetData>"
        "</worksheet>"
    )


def _xlsx_cell(ref: str, value: object | None, style: str) -> str:
    if value is None:
        return f'<c r="{ref}"{style}/>'
    if isinstance(value, int):
        return f'<c r="{ref}"{style}><v>{value}</v></c>'
    text = protect_spreadsheet_text(value)
    return f'<c r="{ref}" t="inlineStr"{style}><is><t>{xml_escape(text)}</t></is></c>'


def _column_name(index: int) -> str:
    result = ""
    current = index
    while current:
        current, remainder = divmod(current - 1, 26)
        result = chr(65 + remainder) + result
    return result


def build_report_html(data: ExportData) -> str:
    account_summary = _html(", ".join(data.accounts) if data.accounts else "No active transactions")
    chart_data = {
        "spendingByCategory": [
            {"label": item.category_name, "value": float(item.total)}
            for item in data.analytics.spending_by_category[:8]
        ],
        "dailySpending": [
            {"label": item.date.isoformat(), "value": float(item.amount)}
            for item in data.analytics.daily_spending
        ],
        "dailyIncome": [
            {"label": item.date.isoformat(), "value": float(item.amount)}
            for item in data.analytics.daily_income
        ],
    }
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Bank Statement Analyzer Report</title>
<style>{_report_css()}</style>
</head>
<body>
<header>
  <p class="eyebrow">Portable local report</p>
  <h1>Bank Statement Analyzer Report</h1>
  <dl class="meta">
    <div><dt>Generated</dt><dd>{_html(data.generated_at.isoformat())}</dd></div>
    <div><dt>Analysis period</dt><dd>{_html(data.analysis_period)}</dd></div>
    <div><dt>Accounts</dt><dd>{account_summary}</dd></div>
  </dl>
  <p class="privacy">{_html(data.privacy_warning)}</p>
</header>
<main>
  {_summary_html(data)}
  {_charts_html()}
  {_recommendations_html(data)}
  {_validation_html(data)}
  {_transactions_html(data)}
</main>
<script>
const reportChartData = {_safe_json(chart_data)};
{_chart_script()}
</script>
</body>
</html>
"""


def _summary_html(data: ExportData) -> str:
    summary = data.analytics
    cards = [
        ("Income", _money(summary.total_income)),
        ("Expenses", _money(summary.total_expenses)),
        ("Net cash flow", _money(summary.net_cash_flow)),
        ("Savings rate", f"{_money(summary.savings_rate)}%"),
        ("Transactions", str(summary.transaction_count)),
        ("Low confidence", str(summary.low_confidence_count)),
    ]
    return (
        '<section class="summary" aria-labelledby="summary-title">'
        '<h2 id="summary-title">Summary Indicators</h2>'
        '<div class="cards">'
        + "".join(
            f"<article><h3>{_html(label)}</h3><p>{_html(value)}</p></article>"
            for label, value in cards
        )
        + "</div></section>"
    )


def _charts_html() -> str:
    return (
        '<section class="charts" aria-labelledby="charts-title">'
        '<h2 id="charts-title">Charts</h2>'
        '<div class="chart-grid">'
        "<figure><figcaption>Spending by category</figcaption>"
        '<canvas id="categoryChart"></canvas></figure>'
        "<figure><figcaption>Daily spending and income</figcaption>"
        '<canvas id="dailyChart"></canvas></figure>'
        "</div></section>"
    )


def _recommendations_html(data: ExportData) -> str:
    rows = "".join(
        "<tr>"
        f"<td>{_html(rec.priority)}</td>"
        f"<td>{_html(rec.title)}</td>"
        f"<td>{_html(rec.supporting_calculation)}</td>"
        f"<td>{_html(rec.source_period)}</td>"
        f"<td>{_html(rec.suggested_action)}</td>"
        "</tr>"
        for rec in data.recommendations
    )
    if not rows:
        rows = '<tr><td colspan="5">No recommendations for this export.</td></tr>'
    return (
        '<section aria-labelledby="recommendations-title">'
        '<h2 id="recommendations-title">Recommendations</h2>'
        "<table><thead><tr><th>Priority</th><th>Title</th><th>Calculation</th>"
        "<th>Source period</th><th>Suggested action</th></tr></thead>"
        f"<tbody>{rows}</tbody></table></section>"
    )


def _validation_html(data: ExportData) -> str:
    rows = "".join(
        "<tr>"
        f"<td>{_html(result.severity)}</td>"
        f"<td>{_html(result.status)}</td>"
        f"<td>{_html(result.check_name)}</td>"
        f"<td>{_html(result.message)}</td>"
        f"<td>{_html(_money(result.difference_amount))}</td>"
        "</tr>"
        for result in data.validations
    )
    if not rows:
        rows = (
            "<tr><td>info</td><td>not_run</td><td>validation</td>"
            "<td>No validation results for this export.</td><td></td></tr>"
        )
    quality = data.analytics
    return (
        '<section aria-labelledby="quality-title">'
        '<h2 id="quality-title">Validation and Data Quality</h2>'
        '<p class="quality">'
        f"Uncategorized transactions: {_html(quality.uncategorized_count)}. "
        f"Low confidence transactions: {_html(quality.low_confidence_count)}. "
        f"Average confidence: {_html(_money(quality.average_confidence))}."
        "</p>"
        "<table><thead><tr><th>Severity</th><th>Status</th><th>Check</th>"
        "<th>Message</th><th>Difference</th></tr></thead>"
        f"<tbody>{rows}</tbody></table></section>"
    )


def _transactions_html(data: ExportData) -> str:
    rows = "".join(
        "<tr>"
        f"<td>{_html(txn.transaction_date)}</td>"
        f"<td>{_html(txn.description)}</td>"
        f"<td>{_html(txn.category_name)}</td>"
        f'<td class="num">{_html(_money(txn.debit_amount))}</td>'
        f'<td class="num">{_html(_money(txn.credit_amount))}</td>'
        f'<td class="num">{_html(_money(txn.amount))}</td>'
        f"<td>{_html(txn.account_label)}</td>"
        f"<td>{'Confirmed' if txn.user_confirmed else 'Unconfirmed'}"
        f"{' / edited ' + str(txn.user_edit_count) + 'x' if txn.user_edit_count else ''}</td>"
        "</tr>"
        for txn in data.transactions
    )
    if not rows:
        rows = '<tr><td colspan="8">No active transactions match these filters.</td></tr>'
    return (
        '<section aria-labelledby="transactions-title">'
        '<h2 id="transactions-title">Transaction Table</h2>'
        "<table><thead><tr><th>Date</th><th>Description</th><th>Category</th>"
        "<th>Debit</th><th>Credit</th><th>Amount</th><th>Account</th><th>User edits</th>"
        f"</tr></thead><tbody>{rows}</tbody></table></section>"
    )


def _report_css() -> str:
    return """
:root{color-scheme:light;--ink:#1c2430;--muted:#5d6877;--line:#d8dee8;
--panel:#f7f9fc;--accent:#146c94;--warn:#8a4f00}
*{box-sizing:border-box}
body{margin:0;font-family:Inter,Segoe UI,Arial,sans-serif;color:var(--ink);
background:#fff;line-height:1.45}
header,main{max-width:1180px;margin:0 auto;padding:28px}
header{border-bottom:1px solid var(--line)}
h1{font-size:32px;margin:4px 0 18px}
h2{font-size:20px;margin:0 0 14px}
.eyebrow{color:var(--accent);font-weight:700;text-transform:uppercase;
font-size:12px;letter-spacing:.08em}
.meta{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;margin:0}
.meta div,.cards article,figure{background:var(--panel);border:1px solid var(--line);
border-radius:8px;padding:14px}
dt,h3,figcaption{font-weight:700;color:var(--muted);font-size:12px;
text-transform:uppercase;margin:0 0 6px}
dd,.cards p{margin:0;font-size:18px;font-weight:700}
.privacy{color:var(--warn);font-weight:700}
section{margin:28px 0}
.cards,.chart-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}
.chart-grid{grid-template-columns:repeat(2,minmax(0,1fr))}
canvas{width:100%;height:260px}
table{width:100%;border-collapse:collapse;font-size:13px}
th,td{padding:8px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}
th{background:var(--panel)}
.num{text-align:right;white-space:nowrap}
.quality{color:var(--muted)}
@media(max-width:760px){
  header,main{padding:18px}
  .meta,.cards,.chart-grid{grid-template-columns:1fr}
  table{font-size:12px}
}
@media print{
  body{font-size:11px}
  header,main{max-width:none;padding:12mm}
  section{break-inside:avoid;margin:14px 0}
  .privacy{border:1px solid var(--line);padding:8px}
  canvas{height:180px}
  a{color:inherit}
}
"""


def _chart_script() -> str:
    return """
function drawBars(canvasId, rows, color) {
  const canvas = document.getElementById(canvasId);
  if (!canvas) return;
  const scale = window.devicePixelRatio || 1;
  const rect = canvas.getBoundingClientRect();
  canvas.width = Math.max(320, rect.width * scale);
  canvas.height = Math.max(220, rect.height * scale);
  const ctx = canvas.getContext('2d');
  ctx.scale(scale, scale);
  ctx.clearRect(0, 0, rect.width, rect.height);
  const max = Math.max(1, ...rows.map((row) => row.value));
  const barWidth = rect.width / Math.max(1, rows.length);
  rows.forEach((row, index) => {
    const height = (rect.height - 54) * (row.value / max);
    const x = index * barWidth + 8;
    const y = rect.height - height - 30;
    ctx.fillStyle = color;
    ctx.fillRect(x, y, Math.max(6, barWidth - 16), height);
    ctx.fillStyle = '#1c2430';
    ctx.font = '11px Arial';
    ctx.save();
    ctx.translate(x, rect.height - 12);
    ctx.rotate(-0.55);
    ctx.fillText(String(row.label).slice(0, 16), 0, 0);
    ctx.restore();
  });
}
function drawDaily() {
  const spending = reportChartData.dailySpending;
  const income = reportChartData.dailyIncome;
  const labels = [...new Set([...spending, ...income].map((row) => row.label))].sort();
  const byLabel = (rows) => new Map(rows.map((row) => [row.label, row.value]));
  const spendMap = byLabel(spending);
  const incomeMap = byLabel(income);
  const rows = labels.flatMap((label) => [
    { label: label + ' expense', value: spendMap.get(label) || 0 },
    { label: label + ' income', value: incomeMap.get(label) || 0 },
  ]);
  drawBars('dailyChart', rows, '#146c94');
}
drawBars('categoryChart', reportChartData.spendingByCategory, '#8a4f00');
drawDaily();
"""
