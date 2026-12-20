"""Answer supported financial questions directly from the dashboard's calculations."""

import re
import unicodedata
from calendar import monthrange
from dataclasses import replace
from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from bank_analyzer_backend.analytics import compute_analytics
from bank_analyzer_backend.models import Category
from bank_analyzer_backend.services.ai.aggregation import AiFilters

MONTH_NAMES = (
    ("enero", "january"),
    ("febrero", "february"),
    ("marzo", "march"),
    ("abril", "april"),
    ("mayo", "may"),
    ("junio", "june"),
    ("julio", "july"),
    ("agosto", "august"),
    ("septiembre", "setiembre", "september"),
    ("octubre", "october"),
    ("noviembre", "november"),
    ("diciembre", "december"),
)
MONTHS = {name: month for month, names in enumerate(MONTH_NAMES, start=1) for name in names}
PERIOD = re.compile(
    r"(?:^|\s)(?:(?:en|durante|in|for) )?"
    rf"(?:(?P<month>{'|'.join(MONTHS)})(?: (?:de )?(?P<month_year>[1-9]\d{{3}}))?"
    r"|(?P<iso_year>[1-9]\d{3})-(?P<iso_month>0[1-9]|1[0-2])"
    r"|(?P<relative>este mes|mes pasado|el mes pasado|this month|last month)"
    r"|(?P<year>[1-9]\d{3}))$"
)
EXPENSE = re.compile(
    r"(?P<english>how much did i spend|total (?:spending|expenses))"
    r"(?: (?:on|for) (?P<english_category>.+))?"
    r"|(?:cuanto (?:gaste|he gastado|se gasto)|gastos? totales?"
    r"|total de gastos?|cuanto fue mi gasto)"
    r"(?: en (?P<category>.+))?"
)
METRICS = (
    (
        "total_income",
        "Ingresos",
        "Income",
        r"cuanto (?:gane|recibi|ingrese)|ingresos(?: totales)?|total de ingresos",
        r"how much did i (?:earn|receive)|(?:total )?income",
    ),
    (
        "net_cash_flow",
        "Flujo de caja",
        "Cash flow",
        r"flujo de caja(?: neto)?|balance neto|cuanto me quedo",
        r"(?:net )?cash flow|net balance",
    ),
    (
        "transaction_count",
        "Movimientos",
        "Transactions",
        r"cuant[oa]s (?:movimientos|transacciones)(?: hay| hice| tuve| tengo)?",
        r"how many transactions(?: are there| did i make)?",
    ),
    (
        "uncategorized_count",
        "Movimientos sin categoría",
        "Uncategorized transactions",
        r"cuant[oa]s (?:movimientos|transacciones) sin categoria(?: hay| tengo)?",
        r"how many uncategorized transactions(?: are there| do i have)?",
    ),
)
CATEGORIES = (
    ("Restaurantes", "Dining", "Restaurants", "Restaurante"),
    ("Supermercado", "Groceries", "Supermercados", "Mercado"),
    ("Transporte", "Transportation", "Transport"),
    ("Vivienda", "Housing"),
    ("Servicios públicos", "Utilities"),
    ("Salud", "Healthcare"),
    ("Compras", "Shopping"),
    ("Suscripciones", "Subscriptions"),
    ("Entretenimiento", "Entertainment"),
    ("Cuidado personal", "Personal Care"),
    ("Mascotas", "Pets"),
    ("Combustible", "Fuel & Gas", "Gasolina"),
    ("Educación", "Education"),
    ("Seguros", "Insurance"),
    ("Comisiones bancarias", "Fees & Charges", "Bank Fees", "Fees", "Comisiones"),
    ("Sin categoría", "Uncategorized"),
)


def normalize_text(text: str) -> str:
    folded = unicodedata.normalize("NFKD", text.casefold())
    return " ".join("".join(char for char in folded if not unicodedata.combining(char)).split())


def _question_period(question: str, today: date) -> tuple[str, date | None, date | None]:
    match = PERIOD.search(question)
    if match is None:
        return re.sub(r" (?:en este periodo|in this period)$", "", question), None, None

    if relative := match["relative"]:
        first = today.replace(day=1)
        if relative in {"mes pasado", "el mes pasado", "last month"}:
            first = date.fromordinal(first.toordinal() - 1).replace(day=1)
        year, month = first.year, first.month
    elif match["iso_year"]:
        year, month = int(match["iso_year"]), int(match["iso_month"])
    elif match["month"]:
        month = MONTHS[match["month"]]
        year = (
            int(match["month_year"]) if match["month_year"] else today.year - (month > today.month)
        )
    else:
        year = int(match["year"])
        return question[: match.start()].strip(), date(year, 1, 1), date(year, 12, 31)

    return (
        question[: match.start()].strip(),
        date(year, month, 1),
        date(year, month, monthrange(year, month)[1]),
    )


def _category_names(session: Session, word: str, english: bool) -> tuple[str, set[str]] | None:
    for aliases in CATEGORIES:
        names = {normalize_text(name) for name in aliases}
        if word in names:
            return aliases[int(english)], names
    for name in session.scalars(select(Category.name).where(Category.kind == "expense")):
        if normalize_text(name) == word:
            return name, {word}
    return None


def _format_money(amount: Decimal, currency: str, english: bool) -> str:
    result = f"{amount:,.2f}"
    if not english:
        result = result.translate(str.maketrans(",.", ".,"))
    return f"{currency} {result}"


def _period_label(filters: AiFilters, english: bool) -> str:
    start, end = filters.date_from, filters.date_to
    if start and end:
        return f"Period: {start} to {end}" if english else f"Periodo: {start} al {end}"
    if start:
        return f"Period: from {start}" if english else f"Periodo: desde {start}"
    if end:
        return f"Period: through {end}" if english else f"Periodo: hasta {end}"
    return (
        "Period: all available records" if english else "Periodo: todos los movimientos disponibles"
    )


def answer_from_analytics(
    session: Session,
    question: str,
    filters: AiFilters,
    *,
    today: date | None = None,
) -> dict[str, str | list[str]] | None:
    query = normalize_text(question).strip("¿?¡!. ")
    query, start, end = _question_period(query, today or date.today())
    query = re.sub(r" (?:en total|in total)$", "", query)
    category_names = None
    if match := EXPENSE.fullmatch(query):
        english = bool(match["english"])
        metric = "total_expenses"
        label = "Total spending" if english else "Gasto total"
        category = match["english_category"] or match["category"]
        if category:
            resolved = _category_names(session, category, english)
            if resolved is None:
                return None
            name, category_names = resolved
            label = f"Spending on {name}" if english else f"Gasto en {name}"
    else:
        for metric_name, spanish_label, english_label, spanish, english_pattern in METRICS:
            english = re.fullmatch(english_pattern, query) is not None
            if english or re.fullmatch(spanish, query):
                metric = metric_name
                label = english_label if english else spanish_label
                break
        else:
            return None

    selected = replace(
        filters,
        date_from=max((d for d in (start, filters.date_from) if d), default=None),
        date_to=min((d for d in (end, filters.date_to) if d), default=None),
    )
    if selected.date_from and selected.date_to and selected.date_from > selected.date_to:
        return {
            "answer": "The requested period does not overlap with your date filters."
            if english
            else "El periodo de la pregunta no coincide con el filtro de fechas.",
            "supporting_data": [],
            "limitations": [],
        }

    summary = compute_analytics(
        session,
        statement_id=selected.statement_id,
        account_id=selected.account_id,
        date_from=selected.date_from,
        date_to=selected.date_to,
    )
    if not summary.transaction_count:
        answer = (
            "There are no transactions in this period."
            if english
            else "No hay movimientos para este periodo."
        )
    elif metric in {"transaction_count", "uncategorized_count"}:
        count = (
            summary.transaction_count
            if metric == "transaction_count"
            else summary.uncategorized_count
        )
        answer = f"{label}: {count}."
    elif len(summary.currencies) != 1:
        answer = (
            "Multiple currencies are present. Choose an account or statement to see a total."
            if english
            else "Hay varias monedas. Filtra por cuenta o extracto para ver un total."
        )
    else:
        amount = {
            "total_income": summary.total_income,
            "net_cash_flow": summary.net_cash_flow,
            "total_expenses": summary.total_expenses,
        }[metric]
        if category_names is not None:
            amount = sum(
                (
                    row.total
                    for row in summary.spending_by_category
                    if normalize_text(row.category_name) in category_names
                ),
                Decimal("0"),
            )
        answer = f"{label}: {_format_money(amount, next(iter(summary.currencies)), english)}."
    return {
        "answer": answer,
        "supporting_data": [_period_label(selected, english)],
        "limitations": [],
    }
