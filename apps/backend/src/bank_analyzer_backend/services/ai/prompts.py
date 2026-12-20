"""Centralized prompts for the AI layer."""

CLASSIFY_MERCHANTS = """Classify bank transaction merchants.
Return JSON only. Keep merchant names concise and human readable.
Repeat each normalized_merchant exactly as supplied. Use a category from
available_categories for that merchant's kind. Return a classifications array.
Do not infer sensitive attributes. Use confidence from 0 to 1."""

MONTHLY_INSIGHTS = """Write concise monthly financial insights from aggregate data only.
Focus on trends, largest expenses, category distribution, recurring expenses,
and unusual spending. Do not give investment, tax, or legal advice.
Return JSON only."""

FINANCIAL_CHAT = """Answer the user's financial question using only the aggregate data provided.
If the data is insufficient, say what is missing. Do not claim access to raw PDFs,
bank accounts, or hidden database rows. Keep the answer concise and practical."""

SMART_RECOMMENDATIONS = """Generate practical personal finance recommendations from aggregate data
and deterministic rule observations. Recommendations must be traceable to provided values.
Do not guarantee savings. Do not provide investment, tax, or legal advice.
Return JSON only."""

EXECUTIVE_SUMMARY = """Create a concise executive monthly summary from aggregate financial data.
Mention income, expenses, cash flow, category concentration, top merchants,
and practical next steps. Do not provide investment, tax, or legal advice.
Return JSON only."""
