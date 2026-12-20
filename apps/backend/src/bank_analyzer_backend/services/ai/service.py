"""High-level AI workflows over structured financial data."""

from __future__ import annotations

import html
import json
from dataclasses import dataclass
from decimal import Decimal
from functools import cached_property
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from bank_analyzer_backend.config import Settings, get_settings
from bank_analyzer_backend.default_categories import DEFAULT_CATEGORIES
from bank_analyzer_backend.models import (
    AiMerchantClassification,
    Category,
    Transaction,
)
from bank_analyzer_backend.recommendations import generate_recommendations
from bank_analyzer_backend.services.ai import prompts
from bank_analyzer_backend.services.ai.aggregation import (
    DISMISSED_AI_SUGGESTION,
    AiFilters,
    aggregate_financial_context,
    display_merchant,
    eligible_for_classification,
    load_ai_transactions,
    month_filters,
    normalize_merchant,
)
from bank_analyzer_backend.services.ai.provider import AiProvider, create_ai_provider


@dataclass(frozen=True)
class MerchantClassificationResult:
    normalized_merchant: str
    merchant: str
    category: str
    subcategory: str | None
    confidence: Decimal
    ai_provider: str
    ai_model: str
    ai_version: str
    prompt_version: str
    cached: bool
    kind: str
    transaction_ids: list[str]


@dataclass(frozen=True)
class ClassificationRun:
    total_transactions: int
    unique_merchants: int
    cached_merchants: int
    ai_requests: int
    classifications: list[MerchantClassificationResult]


class InvalidClassificationReview(ValueError):
    """The classification review request no longer matches an applicable suggestion."""


class AiService:
    def __init__(
        self,
        settings: Settings,
        provider: AiProvider | None = None,
    ) -> None:
        self._settings = settings
        self._configured_provider = provider

    @cached_property
    def _provider(self) -> AiProvider:
        return self._configured_provider or create_ai_provider(self._settings)

    def classify_transactions(
        self,
        session: Session,
        *,
        filters: AiFilters,
        batch_size: int = 20,
    ) -> ClassificationRun:
        transactions = load_ai_transactions(session, filters, uncategorized_only=True)
        merchant_transactions: dict[str, list[Transaction]] = {}
        for transaction in transactions:
            normalized = normalize_merchant(transaction.description)
            if normalized != "unknown":
                merchant_transactions.setdefault(normalized, []).append(transaction)
        cached = _load_cached_classifications(session, list(merchant_transactions))
        missing_keys = [key for key in merchant_transactions if key not in cached]
        categories = _classification_categories(session)
        available_categories = {kind: sorted(names.values()) for kind, names in categories.items()}
        batch_limit = 5 if self._settings.ai_provider == "ollama" else 50

        ai_requests = 0
        for chunk in _chunks(missing_keys, max(1, min(batch_size, batch_limit))):
            payload = {
                "merchants": [
                    {
                        "normalized_merchant": key,
                        "merchant": display_merchant(merchant_transactions[key][0].description),
                        "kind": _transaction_kind(merchant_transactions[key][0]),
                    }
                    for key in chunk
                ],
                "available_categories": available_categories,
                "output_contract": {
                    "normalized_merchant": "copy the exact normalized_merchant from input",
                    "merchant": "clean merchant display name",
                    "category": "choose a category listed for the merchant's kind",
                    "subcategory": "specific subcategory or null",
                    "confidence": "number from 0 to 1",
                },
            }
            response = self._provider.generate_json(
                system_prompt=prompts.CLASSIFY_MERCHANTS,
                user_payload=payload,
                schema=_classification_schema(),
            )
            ai_requests += 1
            for item in _classification_items(response):
                normalized = str(item.get("normalized_merchant", "")).strip()
                if normalized not in chunk or normalized in cached:
                    continue
                transaction = merchant_transactions[normalized][0]
                kind = _transaction_kind(transaction)
                category = _resolve_category_name(categories, kind, str(item.get("category", "")))
                if category is None:
                    continue
                cached[normalized] = _store_classification(
                    session,
                    normalized_merchant=normalized,
                    merchant=str(item.get("merchant") or display_merchant(transaction.description)),
                    category=category,
                    subcategory=_optional_str(item.get("subcategory")),
                    confidence=_confidence(item.get("confidence")),
                    provider_name=self._provider.provider_name,
                    model=self._provider.model,
                    prompt_version=self._settings.ai_prompt_version,
                    raw_response=item,
                )
            session.commit()

        results = []
        for normalized, classification in cached.items():
            group = merchant_transactions[normalized]
            for kind in dict.fromkeys(_transaction_kind(transaction) for transaction in group):
                category = _resolve_category_name(categories, kind, classification.category)
                if category is not None:
                    results.append(
                        _classification_result(
                            classification,
                            category=category,
                            kind=kind,
                            transaction_ids=[
                                transaction.id
                                for transaction in group
                                if _transaction_kind(transaction) == kind
                            ],
                            cached=normalized not in missing_keys,
                        )
                    )
                    break
        return ClassificationRun(
            total_transactions=len(transactions),
            unique_merchants=len(merchant_transactions),
            cached_merchants=len(merchant_transactions) - len(missing_keys),
            ai_requests=ai_requests,
            classifications=sorted(results, key=lambda item: item.normalized_merchant),
        )

    def review_classification(
        self,
        session: Session,
        *,
        normalized_merchant: str,
        transaction_ids: list[str],
        accept: bool,
        category_id: str | None = None,
    ) -> int:
        classification = _load_cached_classifications(session, [normalized_merchant]).get(
            normalized_merchant
        )
        if classification is None:
            raise InvalidClassificationReview("The merchant suggestion could not be found.")
        transactions = [
            transaction
            for transaction in session.scalars(
                select(Transaction).where(
                    Transaction.id.in_(transaction_ids), *eligible_for_classification()
                )
            )
            if normalize_merchant(transaction.description) == normalized_merchant
        ]
        if not transactions:
            return 0
        categories = _classification_categories(session)
        applicable = [
            transaction
            for transaction in transactions
            if _resolve_category_name(
                categories, _transaction_kind(transaction), classification.category
            )
            is not None
        ]
        chosen_category = session.get(Category, category_id) if category_id is not None else None
        if category_id is not None and (
            chosen_category is None
            or any(_transaction_kind(item) != chosen_category.kind for item in applicable)
        ):
            raise InvalidClassificationReview("Choose a category matching the transaction type.")

        updated_count = 0
        for transaction in applicable:
            values: dict[str, Any] = {
                "categorization_source": DISMISSED_AI_SUGGESTION,
                "categorization_confidence": None,
            }
            if accept:
                kind = _transaction_kind(transaction)
                category_name = _resolve_category_name(categories, kind, classification.category)
                if category_name is None:
                    continue
                category = chosen_category or _get_or_create_category(
                    session, category_name, kind=kind
                )
                values = {
                    "category_id": category.id,
                    "categorization_source": "user_correction" if chosen_category else "ai",
                    "categorization_confidence": (
                        Decimal("1.0000") if chosen_category else classification.confidence
                    ),
                    "user_confirmed": True,
                }
            updated = session.scalar(
                update(Transaction)
                .where(
                    Transaction.id == transaction.id,
                    Transaction.description == transaction.description,
                    *eligible_for_classification(),
                )
                .values(**values)
                .returning(Transaction.id)
            )
            updated_count += updated is not None
        session.commit()
        return updated_count

    def monthly_insights(
        self,
        session: Session,
        *,
        year: int,
        month: int,
        account_id: str | None = None,
    ) -> dict[str, Any]:
        context = aggregate_financial_context(session, month_filters(year, month, account_id))
        return self._provider.generate_json(
            system_prompt=prompts.MONTHLY_INSIGHTS,
            user_payload={"month": f"{year:04d}-{month:02d}", "financial_summary": context},
            schema=_insights_schema(),
        )

    def chat(
        self,
        session: Session,
        *,
        question: str,
        filters: AiFilters,
    ) -> dict[str, Any]:
        context = aggregate_financial_context(session, filters)
        return self._provider.generate_json(
            system_prompt=prompts.FINANCIAL_CHAT,
            user_payload={"question": question, "aggregated_results": context},
            schema=_chat_schema(),
        )

    def smart_recommendations(
        self,
        session: Session,
        *,
        filters: AiFilters,
    ) -> dict[str, Any]:
        context = aggregate_financial_context(session, filters)
        deterministic = generate_recommendations(
            session,
            self._settings,
            statement_id=filters.statement_id,
            account_id=filters.account_id,
            date_from=filters.date_from,
            date_to=filters.date_to,
        )
        return self._provider.generate_json(
            system_prompt=prompts.SMART_RECOMMENDATIONS,
            user_payload={
                "financial_summary": context,
                "deterministic_observations": [
                    {
                        "rule_id": rec.rule_id,
                        "priority": rec.priority,
                        "title": rec.title,
                        "supporting_calculation": rec.supporting_calculation,
                        "values": rec.values,
                        "source_period": rec.source_period,
                    }
                    for rec in deterministic
                ],
            },
            schema=_recommendations_schema(),
        )

    def executive_report_html(
        self,
        session: Session,
        *,
        year: int,
        month: int,
        account_id: str | None = None,
    ) -> str:
        filters = month_filters(year, month, account_id)
        context = aggregate_financial_context(session, filters)
        summary = self._provider.generate_json(
            system_prompt=prompts.EXECUTIVE_SUMMARY,
            user_payload={"month": f"{year:04d}-{month:02d}", "financial_summary": context},
            schema=_executive_summary_schema(),
        )
        recommendations = self.smart_recommendations(session, filters=filters)
        return _executive_report_html(
            month=f"{year:04d}-{month:02d}",
            context=context,
            summary=summary,
            recommendations=recommendations,
        )


def _transaction_kind(transaction: Transaction) -> str:
    if transaction.credit_amount and transaction.credit_amount > 0:
        return "income"
    if transaction.debit_amount and transaction.debit_amount > 0:
        return "expense"
    return "income" if transaction.amount > 0 else "expense"


def _classification_categories(session: Session) -> dict[str, dict[str, str]]:
    categories: dict[str, dict[str, str]] = {"income": {}, "expense": {}}
    for default in DEFAULT_CATEGORIES:
        categories[default["kind"]][default["name"].casefold()] = default["name"]
    for category in session.scalars(select(Category)):
        if category.kind in categories:
            categories[category.kind][category.name.casefold()] = category.name
    return categories


def _resolve_category_name(
    categories: dict[str, dict[str, str]], kind: str, name: str
) -> str | None:
    name_key = name.strip().casefold()
    aliases = {
        "restaurants": "dining",
        "transport": "transportation",
        "fees": "fees & charges",
        "transfers": "transfers in" if kind == "income" else "transfers out",
        "other": "other income" if kind == "income" else "other expenses",
    }
    return categories[kind].get(name_key) or categories[kind].get(aliases.get(name_key, ""))


def _load_cached_classifications(
    session: Session,
    normalized_merchants: list[str],
) -> dict[str, AiMerchantClassification]:
    if not normalized_merchants:
        return {}
    rows = session.scalars(
        select(AiMerchantClassification).where(
            AiMerchantClassification.normalized_merchant.in_(normalized_merchants)
        )
    ).all()
    return {row.normalized_merchant: row for row in rows}


def _store_classification(
    session: Session,
    *,
    normalized_merchant: str,
    merchant: str,
    category: str,
    subcategory: str | None,
    confidence: Decimal,
    provider_name: str,
    model: str,
    prompt_version: str,
    raw_response: dict[str, Any],
) -> AiMerchantClassification:
    classification = AiMerchantClassification(
        normalized_merchant=normalized_merchant,
        merchant=merchant[:180],
        category=category[:120],
        subcategory=subcategory[:120] if subcategory else None,
        confidence=confidence,
        ai_provider=provider_name,
        ai_model=model,
        ai_version=model,
        prompt_version=prompt_version,
        raw_response=json.dumps(raw_response, ensure_ascii=True),
    )
    try:
        with session.begin_nested():
            session.add(classification)
            session.flush()
    except IntegrityError:
        existing = _load_cached_classifications(session, [normalized_merchant]).get(
            normalized_merchant
        )
        if existing is None:
            raise
        return existing
    return classification


def _get_or_create_category(session: Session, name: str, *, kind: str) -> Category:
    matching_category = select(Category).where(Category.name == name, Category.kind == kind)
    category = session.scalar(matching_category)
    if category is not None:
        return category
    category = Category(name=name, kind=kind)
    try:
        with session.begin_nested():
            session.add(category)
            session.flush()
    except IntegrityError:
        existing = session.scalar(matching_category)
        if existing is None:
            raise
        return existing
    return category


def _classification_items(response: dict[str, Any]) -> list[dict[str, Any]]:
    items = response.get("classifications")
    if not isinstance(items, list):
        return []
    return [item for item in items if isinstance(item, dict)]


def _classification_result(
    row: AiMerchantClassification,
    *,
    category: str,
    kind: str,
    transaction_ids: list[str],
    cached: bool,
) -> MerchantClassificationResult:
    return MerchantClassificationResult(
        normalized_merchant=row.normalized_merchant,
        merchant=row.merchant,
        category=category,
        subcategory=row.subcategory,
        confidence=row.confidence,
        ai_provider=row.ai_provider,
        ai_model=row.ai_model,
        ai_version=row.ai_version,
        prompt_version=row.prompt_version,
        cached=cached,
        kind=kind,
        transaction_ids=transaction_ids,
    )


def _chunks(values: list[str], size: int) -> list[list[str]]:
    return [values[index : index + size] for index in range(0, len(values), size)]


def _optional_str(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _confidence(value: object) -> Decimal:
    try:
        parsed = Decimal(str(value))
    except Exception:
        return Decimal("0.5000")
    if not parsed.is_finite():
        return Decimal("0.5000")
    return min(Decimal("1.0000"), max(Decimal("0.0000"), parsed)).quantize(Decimal("0.0001"))


def _classification_schema() -> dict[str, Any]:
    item = {
        "type": "object",
        "additionalProperties": False,
        "required": [
            "normalized_merchant",
            "merchant",
            "category",
            "subcategory",
            "confidence",
        ],
        "properties": {
            "normalized_merchant": {"type": "string"},
            "merchant": {"type": "string"},
            "category": {"type": "string"},
            "subcategory": {"type": ["string", "null"]},
            "confidence": {"type": "number", "minimum": 0, "maximum": 1},
        },
    }
    return {
        "title": "merchant_classifications",
        "type": "object",
        "additionalProperties": False,
        "required": ["classifications"],
        "properties": {"classifications": {"type": "array", "items": item}},
    }


def _insights_schema() -> dict[str, Any]:
    return {
        "title": "monthly_insights",
        "type": "object",
        "additionalProperties": False,
        "required": ["summary", "insights", "risks"],
        "properties": {
            "summary": {"type": "string"},
            "insights": {"type": "array", "items": {"type": "string"}},
            "risks": {"type": "array", "items": {"type": "string"}},
        },
    }


def _chat_schema() -> dict[str, Any]:
    return {
        "title": "financial_chat_answer",
        "type": "object",
        "additionalProperties": False,
        "required": ["answer", "supporting_data", "limitations"],
        "properties": {
            "answer": {"type": "string"},
            "supporting_data": {"type": "array", "items": {"type": "string"}},
            "limitations": {"type": "array", "items": {"type": "string"}},
        },
    }


def _recommendations_schema() -> dict[str, Any]:
    item = {
        "type": "object",
        "additionalProperties": False,
        "required": ["title", "reason", "suggested_action", "priority"],
        "properties": {
            "title": {"type": "string"},
            "reason": {"type": "string"},
            "suggested_action": {"type": "string"},
            "priority": {"type": "string", "enum": ["high", "medium", "low"]},
        },
    }
    return {
        "title": "smart_recommendations",
        "type": "object",
        "additionalProperties": False,
        "required": ["recommendations"],
        "properties": {"recommendations": {"type": "array", "items": item}},
    }


def _executive_summary_schema() -> dict[str, Any]:
    return {
        "title": "executive_summary",
        "type": "object",
        "additionalProperties": False,
        "required": ["headline", "summary", "key_points"],
        "properties": {
            "headline": {"type": "string"},
            "summary": {"type": "string"},
            "key_points": {"type": "array", "items": {"type": "string"}},
        },
    }


def _executive_report_html(
    *,
    month: str,
    context: dict[str, Any],
    summary: dict[str, Any],
    recommendations: dict[str, Any],
) -> str:
    category_rows = "".join(
        f"<tr><td>{html.escape(name)}</td><td>{html.escape(str(amount))}</td></tr>"
        for name, amount in context["categories"].items()
    )
    merchant_rows = "".join(
        f"<tr><td>{html.escape(name)}</td><td>{html.escape(str(amount))}</td></tr>"
        for name, amount in context["top_merchants"].items()
    )
    rec_rows = "".join(
        "<li>"
        f"<strong>{html.escape(str(item.get('title', 'Recommendation')))}</strong>: "
        f"{html.escape(str(item.get('suggested_action', 'Review this item.')))}"
        "</li>"
        for item in recommendations.get("recommendations", [])
        if isinstance(item, dict)
    )
    key_points = "".join(
        f"<li>{html.escape(str(point))}</li>" for point in summary.get("key_points", [])
    )
    cards = "".join(
        [
            _report_card("Income", context["income"]),
            _report_card("Expenses", context["expenses"]),
            _report_card("Cash Flow", context["cash_flow"]),
            _report_card("Savings Rate", f"{context['savings_rate']}%"),
        ]
    )
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Executive Financial Report {html.escape(month)}</title>
<style>
body{{font-family:Arial,sans-serif;margin:32px;color:#1c2430;line-height:1.45}}
main{{max-width:980px;margin:0 auto}}h1{{font-size:30px}}h2{{font-size:20px;margin-top:28px}}
.cards{{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px}}
.card{{border:1px solid #d8dee8;border-radius:8px;padding:12px;background:#f7f9fc}}
.label{{font-size:12px;color:#5d6877;text-transform:uppercase;font-weight:700}}
.value{{font-size:20px;font-weight:700}}table{{width:100%;border-collapse:collapse}}
th,td{{text-align:left;border-bottom:1px solid #d8dee8;padding:8px}}
@media print{{body{{margin:12mm}}section{{break-inside:avoid}}}}
</style>
</head>
<body><main>
<h1>{html.escape(str(summary.get("headline", f"Executive Report {month}")))}</h1>
<p>{html.escape(str(summary.get("summary", "")))}</p>
<section class="cards">{cards}</section>
<section><h2>AI Summary</h2><ul>{key_points}</ul></section>
<section><h2>Spending by Category</h2><table><tbody>{category_rows}</tbody></table></section>
<section><h2>Top Merchants</h2><table><tbody>{merchant_rows}</tbody></table></section>
<section><h2>Recommendations</h2><ul>{rec_rows}</ul></section>
</main></body></html>"""


def _report_card(label: str, value: object) -> str:
    return (
        '<div class="card">'
        f'<div class="label">{html.escape(label)}</div>'
        f'<div class="value">{html.escape(str(value))}</div>'
        "</div>"
    )


def get_ai_service() -> AiService:
    settings = get_settings()
    return AiService(settings)
