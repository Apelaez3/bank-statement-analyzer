"""Default category seed data for personal finance categorization."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from bank_analyzer_backend.models import CategorizationRule, Category

# Default categories organized by kind (income/expense)
DEFAULT_CATEGORIES: list[dict[str, str]] = [
    # Income
    {"name": "Salary", "kind": "income"},
    {"name": "Freelance", "kind": "income"},
    {"name": "Investments", "kind": "income"},
    {"name": "Transfers In", "kind": "income"},
    {"name": "Other Income", "kind": "income"},
    # Expenses
    {"name": "Housing", "kind": "expense"},
    {"name": "Utilities", "kind": "expense"},
    {"name": "Groceries", "kind": "expense"},
    {"name": "Dining", "kind": "expense"},
    {"name": "Transportation", "kind": "expense"},
    {"name": "Healthcare", "kind": "expense"},
    {"name": "Entertainment", "kind": "expense"},
    {"name": "Shopping", "kind": "expense"},
    {"name": "Education", "kind": "expense"},
    {"name": "Insurance", "kind": "expense"},
    {"name": "Subscriptions", "kind": "expense"},
    {"name": "Personal Care", "kind": "expense"},
    {"name": "Transfers Out", "kind": "expense"},
    {"name": "Fees & Charges", "kind": "expense"},
    {"name": "Other Expenses", "kind": "expense"},
    {"name": "Pets", "kind": "expense"},
    {"name": "Gym & Fitness", "kind": "expense"},
    {"name": "Fuel & Gas", "kind": "expense"},
    {"name": "Card Payments", "kind": "expense"},
]

# Default keyword rules for common transaction patterns
DEFAULT_RULES: list[dict[str, str | int]] = [
    # Groceries
    {
        "category": "Groceries",
        "name": "Supermarket keyword",
        "rule_type": "keyword",
        "pattern": "supermercado",
        "priority": 500,
    },
    {
        "category": "Groceries",
        "name": "Exito keyword",
        "rule_type": "keyword",
        "pattern": "exito",
        "priority": 500,
    },
    {
        "category": "Groceries",
        "name": "Carulla keyword",
        "rule_type": "keyword",
        "pattern": "carulla",
        "priority": 500,
    },
    {
        "category": "Groceries",
        "name": "Jumbo keyword",
        "rule_type": "keyword",
        "pattern": "jumbo",
        "priority": 500,
    },
    # Dining
    {
        "category": "Dining",
        "name": "Restaurant keyword",
        "rule_type": "keyword",
        "pattern": "restaurante",
        "priority": 500,
    },
    {
        "category": "Dining",
        "name": "Rappi keyword",
        "rule_type": "keyword",
        "pattern": "rappi",
        "priority": 500,
    },
    {
        "category": "Dining",
        "name": "iFood keyword",
        "rule_type": "keyword",
        "pattern": "ifood",
        "priority": 500,
    },
    # Transportation
    {
        "category": "Transportation",
        "name": "Uber keyword",
        "rule_type": "keyword",
        "pattern": "uber",
        "priority": 500,
    },
    {
        "category": "Transportation",
        "name": "Didi keyword",
        "rule_type": "keyword",
        "pattern": "didi",
        "priority": 500,
    },
    {
        "category": "Transportation",
        "name": "Gasolina keyword",
        "rule_type": "keyword",
        "pattern": "gasolina",
        "priority": 500,
    },
    {
        "category": "Transportation",
        "name": "Peaje keyword",
        "rule_type": "keyword",
        "pattern": "peaje",
        "priority": 500,
    },
    # Utilities
    {
        "category": "Utilities",
        "name": "EPM keyword",
        "rule_type": "keyword",
        "pattern": "epm",
        "priority": 500,
    },
    {
        "category": "Utilities",
        "name": "Energia keyword",
        "rule_type": "keyword",
        "pattern": "energia",
        "priority": 500,
    },
    {
        "category": "Utilities",
        "name": "Acueducto keyword",
        "rule_type": "keyword",
        "pattern": "acueducto",
        "priority": 500,
    },
    # Subscriptions
    {
        "category": "Subscriptions",
        "name": "Netflix keyword",
        "rule_type": "keyword",
        "pattern": "netflix",
        "priority": 500,
    },
    {
        "category": "Subscriptions",
        "name": "Spotify keyword",
        "rule_type": "keyword",
        "pattern": "spotify",
        "priority": 500,
    },
    {
        "category": "Subscriptions",
        "name": "Amazon Prime keyword",
        "rule_type": "keyword",
        "pattern": "prime video",
        "priority": 500,
    },
    # Fees & Charges
    {
        "category": "Fees & Charges",
        "name": "Cuota manejo keyword",
        "rule_type": "keyword",
        "pattern": "cuota de manejo",
        "priority": 500,
    },
    {
        "category": "Fees & Charges",
        "name": "Comision keyword",
        "rule_type": "keyword",
        "pattern": "comision",
        "priority": 500,
    },
    {
        "category": "Fees & Charges",
        "name": "GMF keyword",
        "rule_type": "keyword",
        "pattern": "gmf",
        "priority": 500,
    },
    # Transfers
    {
        "category": "Transfers Out",
        "name": "Transferencia keyword",
        "rule_type": "keyword",
        "pattern": "transferencia",
        "priority": 600,
    },
    # Salary
    {
        "category": "Salary",
        "name": "Nomina keyword",
        "rule_type": "keyword",
        "pattern": "nomina",
        "priority": 500,
    },
    {
        "category": "Salary",
        "name": "Pago nomina keyword",
        "rule_type": "keyword",
        "pattern": "pago nomina",
        "priority": 400,
    },
    # --- Merchant-specific rules (priority 10 = highest) ---
    # Transportation
    {"category": "Transportation", "name": "DLO*Didi", "rule_type": "keyword", "pattern": "DLO*Didi", "priority": 10},
    {"category": "Transportation", "name": "UBER RIDES", "rule_type": "keyword", "pattern": "UBER RIDES", "priority": 10},
    {"category": "Transportation", "name": "CALI transport", "rule_type": "keyword", "pattern": "CALI", "priority": 10},
    # Fuel & Gas
    {"category": "Fuel & Gas", "name": "EDS gas station", "rule_type": "keyword", "pattern": "EDS", "priority": 10},
    {"category": "Fuel & Gas", "name": "GLOBOLLANTAS", "rule_type": "keyword", "pattern": "GLOBOLLANTAS", "priority": 10},
    # Utilities
    {"category": "Utilities", "name": "EMCALI", "rule_type": "keyword", "pattern": "EMCALI", "priority": 10},
    {"category": "Utilities", "name": "MOVISTAR", "rule_type": "keyword", "pattern": "MOVISTAR", "priority": 10},
    # Personal Care
    {"category": "Personal Care", "name": "ALEXIS CL haircut", "rule_type": "keyword", "pattern": "ALEXIS CL", "priority": 10},
    # Gym & Fitness
    {"category": "Gym & Fitness", "name": "SMART FIT", "rule_type": "keyword", "pattern": "SMART FIT", "priority": 10},
    # Dining
    {"category": "Dining", "name": "AZUL RESTAURANTE", "rule_type": "keyword", "pattern": "AZUL RESTAURANTE", "priority": 10},
    {"category": "Dining", "name": "BUTCHER", "rule_type": "keyword", "pattern": "BUTCHER", "priority": 10},
    {"category": "Dining", "name": "CREPES Y WAFFLES", "rule_type": "keyword", "pattern": "CREPES Y WAFFLES", "priority": 10},
    {"category": "Dining", "name": "DOMINOS PIZZA", "rule_type": "keyword", "pattern": "DOMINOS PIZZA", "priority": 10},
    {"category": "Dining", "name": "ELSA BAR", "rule_type": "keyword", "pattern": "ELSA BAR", "priority": 10},
    {"category": "Dining", "name": "FRANCO PASTELERIA", "rule_type": "keyword", "pattern": "FRANCO PASTELERIA", "priority": 10},
    {"category": "Dining", "name": "FRISBY", "rule_type": "keyword", "pattern": "FRISBY", "priority": 10},
    {"category": "Dining", "name": "HAMBURGUESAS EL CORRAL", "rule_type": "keyword", "pattern": "HAMBURGUESAS EL CORRAL", "priority": 10},
    {"category": "Dining", "name": "Juan Valdez", "rule_type": "keyword", "pattern": "Juan Valdez", "priority": 10},
    {"category": "Dining", "name": "KOKORIKO", "rule_type": "keyword", "pattern": "KOKORIKO", "priority": 10},
    {"category": "Dining", "name": "LA SIRENA GOURTMET", "rule_type": "keyword", "pattern": "LA SIRENA GOURTMET", "priority": 10},
    {"category": "Dining", "name": "PANADERIA EL MOLINO", "rule_type": "keyword", "pattern": "PANADERIA EL MOLINO", "priority": 10},
    {"category": "Dining", "name": "PROTEANDCO", "rule_type": "keyword", "pattern": "PROTEANDCO", "priority": 10},
    {"category": "Dining", "name": "REST Y COMIDA RAPI", "rule_type": "keyword", "pattern": "REST Y COMIDA RAPI", "priority": 10},
    {"category": "Dining", "name": "SALSAMENTARIA", "rule_type": "keyword", "pattern": "SALSAMENTARIA", "priority": 10},
    {"category": "Dining", "name": "STARBUCKS", "rule_type": "keyword", "pattern": "STARBUCKS", "priority": 10},
    {"category": "Dining", "name": "DEJAMU", "rule_type": "keyword", "pattern": "DEJAMU", "priority": 10},
    {"category": "Dining", "name": "FO CANAS GORDAS", "rule_type": "keyword", "pattern": "FO CANAS GORDAS", "priority": 10},
    # Groceries
    {"category": "Groceries", "name": "CARULLA", "rule_type": "keyword", "pattern": "CARULLA", "priority": 10},
    {"category": "Groceries", "name": "EXITO", "rule_type": "keyword", "pattern": "EXITO", "priority": 10},
    {"category": "Groceries", "name": "JUMBO", "rule_type": "keyword", "pattern": "JUMBO", "priority": 10},
    {"category": "Groceries", "name": "MERCAMIO", "rule_type": "keyword", "pattern": "MERCAMIO", "priority": 10},
    {"category": "Groceries", "name": "RAPIFRUVER", "rule_type": "keyword", "pattern": "RAPIFRUVER", "priority": 10},
    {"category": "Groceries", "name": "TIENDAS ARA", "rule_type": "keyword", "pattern": "TIENDAS ARA", "priority": 10},
    {"category": "Groceries", "name": "TIENDA MIXTA", "rule_type": "keyword", "pattern": "TIENDA MIXTA", "priority": 10},
    {"category": "Groceries", "name": "COOTRAEMCALI", "rule_type": "keyword", "pattern": "COOTRAEMCALI", "priority": 10},
    # Shopping
    {"category": "Shopping", "name": "AMAZON RETA", "rule_type": "keyword", "pattern": "AMAZON RETA", "priority": 10},
    {"category": "Shopping", "name": "DOLLARCITY", "rule_type": "keyword", "pattern": "DOLLARCITY", "priority": 10},
    {"category": "Shopping", "name": "OUTLET PRYCA", "rule_type": "keyword", "pattern": "OUTLET PRYCA", "priority": 10},
    {"category": "Shopping", "name": "MERCADO PAGO*ESPRIT", "rule_type": "keyword", "pattern": "MERCADO PAGO*ESPRIT", "priority": 10},
    {"category": "Shopping", "name": "MERCADO PAGO*BUSCALIBR", "rule_type": "keyword", "pattern": "MERCADO PAGO*BUSCALIBR", "priority": 10},
    {"category": "Shopping", "name": "LASKIN", "rule_type": "keyword", "pattern": "LASKIN", "priority": 10},
    {"category": "Shopping", "name": "UNICENTRO CALI", "rule_type": "keyword", "pattern": "UNICENTRO CALI", "priority": 10},
    # Subscriptions
    {"category": "Subscriptions", "name": "APPLE.COM", "rule_type": "keyword", "pattern": "APPLE.COM", "priority": 10},
    {"category": "Subscriptions", "name": "OPENAI", "rule_type": "keyword", "pattern": "OPENAI", "priority": 10},
    # Healthcare
    {"category": "Healthcare", "name": "COMPANIA DE MEDICINA", "rule_type": "keyword", "pattern": "COMPANIA DE MEDICINA", "priority": 10},
    {"category": "Healthcare", "name": "DROGUERIA", "rule_type": "keyword", "pattern": "DROGUERIA", "priority": 10},
    # Education
    {"category": "Education", "name": "UNIVALLE", "rule_type": "keyword", "pattern": "UNIVALLE", "priority": 10},
    # Pets
    {"category": "Pets", "name": "MERCPAGO*LAIKA", "rule_type": "keyword", "pattern": "MERCPAGO*LAIKA", "priority": 10},
    {"category": "Pets", "name": "LAS MASCOTIENDA", "rule_type": "keyword", "pattern": "LAS MASCOTIENDA", "priority": 10},
    # Card Payments
    {"category": "Card Payments", "name": "SUCURSAL VIRTUAL", "rule_type": "keyword", "pattern": "SUCURSAL VIRTUAL", "priority": 10},
    {"category": "Card Payments", "name": "APLICACION A FAV", "rule_type": "keyword", "pattern": "APLICACION A FAV", "priority": 10},
    {"category": "Card Payments", "name": "TRASLADO A FAVO", "rule_type": "keyword", "pattern": "TRASLADO A FAVO", "priority": 10},
    # Entertainment
    {"category": "Entertainment", "name": "TU BOLETA", "rule_type": "keyword", "pattern": "TU BOLETA", "priority": 10},
    # Fees
    {"category": "Fees & Charges", "name": "DE MANEJ", "rule_type": "keyword", "pattern": "DE MANEJ", "priority": 10},
    # Other
    {"category": "Other Expenses", "name": "IGLESIA COMUNIDAD", "rule_type": "keyword", "pattern": "IGLESIA COMUNIDAD", "priority": 10},
]


def seed_default_categories(session: Session) -> list[Category]:
    """Seed the database with default categories if they don't exist.

    Returns the list of all categories (existing + newly created).
    """
    existing_stmt = select(Category)
    existing = {(c.name, c.kind) for c in session.scalars(existing_stmt).all()}

    created: list[Category] = []
    for cat_data in DEFAULT_CATEGORIES:
        key = (cat_data["name"], cat_data["kind"])
        if key not in existing:
            category = Category(name=cat_data["name"], kind=cat_data["kind"])
            session.add(category)
            created.append(category)

    if created:
        session.flush()

    # Return all categories
    return list(session.scalars(select(Category)).all())


def seed_default_rules(session: Session) -> list[CategorizationRule]:
    """Seed default categorization rules if they don't exist.

    Requires categories to already exist. Returns newly created rules.
    """
    # Load categories by name
    categories = {c.name: c for c in session.scalars(select(Category)).all()}

    # Check existing rules
    existing_rules = {r.name for r in session.scalars(select(CategorizationRule)).all()}

    created: list[CategorizationRule] = []
    for rule_data in DEFAULT_RULES:
        rule_name = str(rule_data["name"])
        category_name = str(rule_data["category"])

        if rule_name in existing_rules:
            continue
        if category_name not in categories:
            continue

        rule = CategorizationRule(
            category_id=categories[category_name].id,
            name=rule_name,
            rule_type=str(rule_data["rule_type"]),
            pattern=str(rule_data["pattern"]),
            priority=int(rule_data["priority"]),
            enabled=True,
        )
        session.add(rule)
        created.append(rule)

    if created:
        session.flush()

    return created
