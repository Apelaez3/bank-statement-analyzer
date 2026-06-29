"""High-level AI workflows over structured financial data."""

from __future__ import annotations

import html
import json
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from bank_analyzer_backend.config import Settings, get_settings
from bank_analyzer_backend.models import (
    AiMerchantClassification,
    Category,
    MerchantMapping,
    Transaction,
)
from bank_analyzer_backend.recommendations import generate_recommendations
from bank_analyzer_backend.services.ai import prompts
from bank_analyzer_backend.services.ai.aggregation import (
    AiFilters,
    aggregate_financial_context,
    display_merchant,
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


@dataclass(frozen=True)
class ClassificationRun:
    total_transactions: int
    unique_merchants: int
    cached_merchants: int
    ai_requests: int
    classifications: list[MerchantClassificationResult]


class AiService:
    def __init__(
        self,
        settings: Settings,
        provider: AiProvider | None = None,
    ) -> None:
        self._settings = settings
        self._provider = provider or create_ai_provider(settings)

    def classify_transactions(
        self,
        session: Session,
        *,
        filters: AiFilters,
        batch_size: int = 20,
    ) -> ClassificationRun:
        transactions = load_ai_transactions(session, filters)
        merchant_samples = _merchant_samples(transactions)
        cached = _load_cached_classifications(session, list(merchant_samples))
        missing_keys = [key for key in merchant_samples if key not in cached]

        ai_requests = 0
        for chunk in _chunks(missing_keys, max(1, min(batch_size, 50))):
            payload = {
                "merchants": [merchant_samples[key] for key in chunk],
                "output_contract": {
                    "merchant": "clean merchant display name",
                    "category": "personal finance category",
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
                if normalized not in merchant_samples:
                    continue
                cached[normalized] = _store_classification(
                    session,
                    normalized_merchant=normalized,
                    merchant=str(item.get("merchant") or merchant_samples[normalized]["merchant"]),
                    category=str(item.get("category") or "Other"),
                    subcategory=_optional_str(item.get("subcategory")),
                    confidence=_confidence(item.get("confidence")),
                    provider_name=self._provider.provider_name,
                    model=self._provider.model,
                    prompt_version=self._settings.ai_prompt_version,
                    raw_response=item,
                )

        for transaction in transactions:
            normalized = normalize_merchant(transaction.description)
            classification = cached.get(normalized)
            if classification is None:
                continue
            _apply_classification(session, transaction, classification)

        session.commit()
        results = [
            _classification_result(
                classification,
                cached=classification.normalized_merchant not in missing_keys,
            )
            for classification in cached.values()
        ]
        return ClassificationRun(
            total_transactions=len(transactions),
            unique_merchants=len(merchant_samples),
            cached_merchants=len(merchant_samples) - len(missing_keys),
            ai_requests=ai_requests,
            classifications=sorted(results, key=lambda item: item.normalized_merchant),
        )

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


def _merchant_samples(transactions: list[Transaction]) -> dict[str, dict[str, Any]]:
    samples: dict[str, dict[str, Any]] = {}
    for transaction in transactions:
        normalized = normalize_merchant(transaction.description)
        if normalized in samples:
            continue
        samples[normalized] = {
            "normalized_merchant": normalized,
            "merchant": display_merchant(transaction.description),
            "description": transaction.description,
            "amount": str(transaction.amount),
            "date": transaction.transaction_date.isoformat()
            if transaction.transaction_date
            else None,
        }
    return samples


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
    session.add(classification)
    session.flush()
    return classification


def _apply_classification(
    session: Session,
    transaction: Transaction,
    classification: AiMerchantClassification,
) -> None:
    mapping = session.scalars(
        select(MerchantMapping).where(
            MerchantMapping.normalized_name == classification.normalized_merchant
        )
    ).first()
    if mapping is None:
        mapping = MerchantMapping(
            normalized_name=classification.normalized_merchant,
            display_name=classification.merchant,
        )
        session.add(mapping)
        session.flush()
    category = _get_or_create_category(
        session,
        classification.category,
        kind="income" if transaction.amount > Decimal("0") else "expense",
    )
    transaction.merchant_mapping_id = mapping.id
    transaction.category_id = category.id
    transaction.categorization_source = "ai"
    transaction.categorization_confidence = classification.confidence


def _get_or_create_category(session: Session, name: str, *, kind: str) -> Category:
    category = session.scalars(
        select(Category).where(Category.name == name, Category.kind == kind)
    ).first()
    if category is not None:
        return category
    category = Category(name=name, kind=kind)
    session.add(category)
    session.flush()
    return category


def _classification_items(response: dict[str, Any]) -> list[dict[str, Any]]:
    items = response.get("classifications")
    if not isinstance(items, list):
        return []
    return [item for item in items if isinstance(item, dict)]


def _classification_result(
    row: AiMerchantClassification,
    *,
    cached: bool,
) -> MerchantClassificationResult:
    return MerchantClassificationResult(
        normalized_merchant=row.normalized_merchant,
        merchant=row.merchant,
        category=row.category,
        subcategory=row.subcategory,
        confidence=row.confidence,
        ai_provider=row.ai_provider,
        ai_model=row.ai_model,
        ai_version=row.ai_version,
        prompt_version=row.prompt_version,
        cached=cached,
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
