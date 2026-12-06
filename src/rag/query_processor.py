"""Normalize, understand, and route StartupLens questions."""

from __future__ import annotations

import re

from langchain_groq import ChatGroq

from src.rag.config import settings
from src.rag.groq import invoke_groq_with_rotation
from src.rag.schemas import QueryIntelligence


_CURRENCY_SYMBOLS = {"$": "USD", "₹": "INR", "€": "EUR", "£": "GBP"}
_SCALES = {"k": "thousand", "m": "million", "b": "billion"}
_ABBREVIATIONS = {
    "B2B": "business-to-business",
    "B2C": "business-to-consumer",
    "D2C": "direct-to-consumer",
    "SaaS": "software as a service",
    "FinTech": "financial technology",
    "HealthTech": "healthcare technology",
    "EdTech": "education technology",
}
_SECTOR_ALIASES = {
    "finance and insurance": ("finance and insurance", "fintech", "financial technology"),
    "health care": ("health care", "healthcare", "healthtech", "healthcare technology"),
    "retail trade": ("retail trade", "retail", "e-commerce", "ecommerce"),
    "information": ("information sector", "edtech", "saas", "software"),
    "manufactures": ("manufactures", "manufacturing", "hardware"),
    "food and services": ("food and services", "foodtech", "food services", "restaurant"),
    "accommodation and food services": ("accommodation and food services",),
}
_FAILURE_REASON_ALIASES = {
    "Giants": ("giants", "dominant incumbent", "large incumbent"),
    "No Budget": ("no budget", "funding shortage", "ran out of cash"),
    "Competition": ("competition", "competitive pressure", "competitor"),
    "Poor Market Fit": ("poor market fit", "product-market fit", "pmf"),
    "Acquisition Stagnation": ("acquisition stagnation", "customer acquisition"),
    "High Operational Costs": ("high operational costs", "operational costs", "high costs"),
    "Platform Dependency": ("platform dependency", "platform dependence"),
    "Monetization Failure": ("monetization failure", "monetization"),
    "Niche Limits": ("niche limits", "limited niche"),
    "Execution Flaws": ("execution flaws", "poor execution"),
    "Trend Shifts": ("trend shifts", "market shift", "changing trends"),
    "Toxicity/Trust Issues": ("trust issues", "toxicity"),
    "Regulatory Pressure": ("regulatory pressure", "regulation", "regulatory"),
    "Overhype": ("overhype", "hype"),
}


def normalize_query(query: str) -> str:
    """Normalize whitespace, currency shorthand, and common startup acronyms."""
    text = re.sub(r"\s+", " ", query or "").strip()

    currency_pattern = re.compile(
        r"(?P<symbol>[$₹€£])\s*(?P<amount>\d[\d,]*(?:\.\d+)?)\s*(?P<scale>[KMB])?\b",
        re.IGNORECASE,
    )

    def expand_currency(match: re.Match[str]) -> str:
        currency = _CURRENCY_SYMBOLS[match.group("symbol")]
        amount = match.group("amount").replace(",", "")
        scale = _SCALES.get((match.group("scale") or "").lower(), "")
        return f"{currency} {amount}{(' ' + scale) if scale else ''}"

    text = currency_pattern.sub(expand_currency, text)
    for abbreviation, expansion in _ABBREVIATIONS.items():
        text = re.sub(rf"\b{re.escape(abbreviation)}\b", expansion, text, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", text).strip()


def _route_fallback(query: str) -> str:
    lowered = query.casefold()
    aggregate_terms = (
        "how many", "average", "avg", "median", "total", "sum of",
        "most common", "distribution", "percentage", "compare", "count of",
    )
    ranked_aggregate = re.search(
        r"\btop\s+\d*\s*(?:failure|failed|startup|sector|industry|funding|risk|reason)", lowered
    )
    if any(term in lowered for term in aggregate_terms) or ranked_aggregate:
        return "sql_analytics"
    if re.search(r"\b(?:2025|2026)\b", lowered) and re.search(
        r"\b(new|latest|recent|current|brand.new|launched|launch|event|startup|company)\b", lowered
    ):
        return "web_fallback"
    return "hybrid_rag"


def _fallback_filters(query: str) -> dict:
    lowered = query.casefold()
    filters: dict = {}

    for sector, aliases in _SECTOR_ALIASES.items():
        if any(re.search(rf"\b{re.escape(alias)}\b", lowered) for alias in aliases):
            filters["sector"] = sector
            break

    money = list(re.finditer(
        r"\b(?:usd\s*)?(\d[\d,]*(?:\.\d+)?)\s*(thousand|million|billion|k|m|b)\b",
        lowered,
    ))
    for match in money:
        amount = float(match.group(1).replace(",", ""))
        scale = match.group(2)
        amount *= {"thousand": 1e3, "k": 1e3, "million": 1e6, "m": 1e6, "billion": 1e9, "b": 1e9}[scale]
        prefix = lowered[max(0, match.start() - 32):match.start()]
        suffix = lowered[match.end():match.end() + 24]
        if re.search(r"\b(minimum|at least|over|above|more than|greater than)\b|>=\s*$", prefix) or re.match(r"\s*(?:or more|and up)", suffix):
            filters["min_funding_usd"] = amount
        elif re.search(r"\b(maximum|at most|under|below|less than|up to)\b|<=\s*$", prefix) or re.match(r"\s*(?:or less|and below)", suffix):
            filters["max_funding_usd"] = amount

    reasons = []
    explicit_failure_filter = re.search(
        r"\b(?:failure reasons?|failed due to|failures? due to|failures? caused by|because of)\b",
        lowered,
    )
    if explicit_failure_filter:
        for reason, aliases in _FAILURE_REASON_ALIASES.items():
            if any(alias in lowered for alias in aliases):
                reasons.append(reason)
    if reasons:
        filters["failure_reasons"] = reasons
    return filters


def _fallback_intelligence(cleaned_query: str) -> QueryIntelligence:
    return QueryIntelligence(
        cleaned_query=cleaned_query,
        canonical_concept=cleaned_query,
        industry="",
        business_model="",
        sub_queries=[
            f"{cleaned_query}: product, customer, and business model",
            f"{cleaned_query}: incumbent competitors and market alternatives",
            f"{cleaned_query}: market demand, unit economics, and failure risks",
        ],
        extracted_filters=_fallback_filters(cleaned_query),
        route=_route_fallback(cleaned_query),
    )


def analyze_and_route_query(query: str) -> QueryIntelligence:
    """Make one structured Groq call, with deterministic fallback on failure."""
    cleaned_query = normalize_query(query)
    if not cleaned_query:
        return _fallback_intelligence("")

    prompt = f"""Analyze and route this startup-related user query. Return a QueryIntelligence object.

Rules:
- cleaned_query must be the normalized user query below.
- canonical_concept translates metaphorical pitches (for example, 'Uber for dog walking') into a concise canonical product and business-model description.
- sub_queries must contain 2 or 3 orthogonal retrieval questions: (1) product and business model, (2) incumbent competition, and (3) market, demand, or unit-economics risks. Combine only where necessary to stay within three.
- extracted_filters may contain only filters explicitly implied by the query. Supported keys are sector (use dataset sector names), min_funding_usd, max_funding_usd, and failure_reasons (dataset failure-category names). Omit uncertain or inferred filters. Do not invent a sector or failure category.
- route must be exactly one of: sql_analytics, web_fallback, hybrid_rag.
- Choose sql_analytics for dataset-wide aggregate/statistical questions such as counts, averages, top/common failure categories, or comparisons across records.
- Choose web_fallback only when the user explicitly asks for brand-new 2025–2026 events or startups outside historical failure records.
- Choose hybrid_rag for startup idea validation and historical failure-case retrieval; this is the default.

Normalized query: {cleaned_query}
"""

    try:
        result = invoke_groq_with_rotation(
            lambda current_key: ChatGroq(
                model=settings.ROUTER_MODEL_NAME,
                temperature=0.0,
                timeout=20,
                max_retries=0,
                groq_api_key=current_key,
            ).with_structured_output(QueryIntelligence),
            prompt,
        )
        if not isinstance(result, QueryIntelligence):
            result = QueryIntelligence.model_validate(result)
        result.cleaned_query = cleaned_query
        result.route = result.route if result.route in {"sql_analytics", "web_fallback", "hybrid_rag"} else "hybrid_rag"
        result.sub_queries = result.sub_queries[:3]
        return result
    except Exception:
        return _fallback_intelligence(cleaned_query)
