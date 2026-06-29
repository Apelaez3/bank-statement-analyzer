"""Rule-based transaction categorization engine.

Categorization precedence (highest to lowest):
1. User corrections (user_confirmed transactions are never overwritten).
2. User-created rules (lowest priority number = highest precedence).
3. Exact merchant mappings.
4. Keyword rules.
5. Regular-expression rules.
6. Uncategorized fallback (no category assigned).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from bank_analyzer_backend.models import (
    CategorizationRule,
    Category,
    MerchantMapping,
    Transaction,
)


@dataclass(frozen=True)
class CategorizationResult:
    """Result of categorizing a single transaction."""

    category_id: str | None
    category_name: str | None
    source: str  # "user_correction", "rule", "merchant_mapping", "uncategorized"
    confidence: Decimal
    rule_id: str | None = None


def categorize_transaction(
    transaction: Transaction,
    rules: list[CategorizationRule],
    merchant_mappings: dict[str, MerchantMapping],
    merchant_category_map: dict[str, Category],
    *,
    respect_user_confirmed: bool = True,
) -> CategorizationResult:
    """Categorize a single transaction using the rule precedence chain.

    Args:
        transaction: The transaction to categorize.
        rules: Rules sorted by priority ascending (lower number = higher precedence).
        merchant_mappings: Normalized merchant name -> MerchantMapping.
        merchant_category_map: Merchant mapping id -> Category.
        respect_user_confirmed: If True, skip transactions already confirmed by user.

    Returns:
        A CategorizationResult with the assigned category or uncategorized.
    """
    # 1. Respect user-confirmed categorizations
    if respect_user_confirmed and transaction.user_confirmed and transaction.category_id:
        return CategorizationResult(
            category_id=transaction.category_id,
            category_name=transaction.category.name if transaction.category else None,
            source="user_correction",
            confidence=Decimal("1.0000"),
        )

    description = transaction.description.lower().strip()

    # 2-5. Apply rules in priority order (covers user rules, keyword, and regex)
    for rule in rules:
        if not rule.enabled:
            continue
        if _rule_matches(rule, description):
            return CategorizationResult(
                category_id=rule.category_id,
                category_name=rule.category.name if rule.category else None,
                source="rule",
                confidence=Decimal("0.9000"),
                rule_id=rule.id,
            )

    # 3. Exact merchant mapping (checked after rules since user rules override)
    if merchant_mappings:
        normalized_desc = _normalize_merchant(description)
        if normalized_desc in merchant_mappings:
            mapping = merchant_mappings[normalized_desc]
            if mapping.id in merchant_category_map:
                category = merchant_category_map[mapping.id]
                return CategorizationResult(
                    category_id=category.id,
                    category_name=category.name,
                    source="merchant_mapping",
                    confidence=Decimal("0.8500"),
                )

    # 6. Uncategorized fallback
    return CategorizationResult(
        category_id=None,
        category_name=None,
        source="uncategorized",
        confidence=Decimal("0.0000"),
    )


def categorize_transactions(
    session: Session,
    transactions: list[Transaction],
    *,
    respect_user_confirmed: bool = True,
) -> list[CategorizationResult]:
    """Categorize a batch of transactions.

    Loads rules and merchant mappings from the database once, then applies
    categorization to each transaction.
    """
    rules = _load_enabled_rules(session)
    merchant_mappings = _load_merchant_mappings(session)
    merchant_category_map = _load_merchant_category_map(session, merchant_mappings)

    results: list[CategorizationResult] = []
    for txn in transactions:
        result = categorize_transaction(
            txn,
            rules,
            merchant_mappings,
            merchant_category_map,
            respect_user_confirmed=respect_user_confirmed,
        )
        results.append(result)
    return results


def apply_categorization(
    session: Session,
    transactions: list[Transaction],
    *,
    respect_user_confirmed: bool = True,
) -> list[CategorizationResult]:
    """Categorize transactions and persist the results.

    Transactions that are user_confirmed are skipped unless respect_user_confirmed=False.
    """
    results = categorize_transactions(
        session, transactions, respect_user_confirmed=respect_user_confirmed
    )
    for txn, result in zip(transactions, results, strict=True):
        if result.source == "user_correction":
            continue  # Do not overwrite user-confirmed
        txn.category_id = result.category_id
        txn.categorization_source = result.source
        txn.categorization_confidence = result.confidence
    session.flush()
    return results


def _rule_matches(rule: CategorizationRule, description: str) -> bool:
    """Check if a rule matches the given description."""
    pattern = rule.pattern.lower().strip()
    rule_type = rule.rule_type.lower()

    if rule_type == "exact":
        return description == pattern
    elif rule_type == "keyword":
        return pattern in description
    elif rule_type == "regex":
        try:
            return bool(re.search(pattern, description))
        except re.error:
            return False
    return False


def _normalize_merchant(description: str) -> str:
    """Normalize a transaction description to match against merchant mappings."""
    # Remove extra whitespace, keep lowercase
    return re.sub(r"\s+", " ", description.strip())


def _load_enabled_rules(session: Session) -> list[CategorizationRule]:
    """Load all enabled categorization rules ordered by priority."""
    stmt = (
        select(CategorizationRule)
        .where(CategorizationRule.enabled.is_(True))
        .order_by(CategorizationRule.priority.asc())
    )
    return list(session.scalars(stmt).all())


def _load_merchant_mappings(session: Session) -> dict[str, MerchantMapping]:
    """Load all merchant mappings keyed by normalized name."""
    stmt = select(MerchantMapping)
    return {m.normalized_name.lower(): m for m in session.scalars(stmt).all()}


def _load_merchant_category_map(
    session: Session, merchant_mappings: dict[str, MerchantMapping]
) -> dict[str, Category]:
    """Build a mapping from merchant_mapping_id to Category via transactions."""
    # For now, merchant mappings don't have a direct category_id.
    # We look up categories through transactions that have both a merchant mapping and a category.
    # This is a lightweight approach for local use.
    if not merchant_mappings:
        return {}
    mapping_ids = [m.id for m in merchant_mappings.values()]
    stmt = (
        select(Transaction)
        .where(
            Transaction.merchant_mapping_id.in_(mapping_ids),
            Transaction.category_id.isnot(None),
            Transaction.user_confirmed.is_(True),
        )
        .distinct(Transaction.merchant_mapping_id)
    )
    result: dict[str, Category] = {}
    for txn in session.scalars(stmt).all():
        if txn.merchant_mapping_id and txn.category:
            result[txn.merchant_mapping_id] = txn.category
    return result
