"""LangGraph Corrective RAG pipeline for historical startup failure analysis."""

import asyncio
import atexit
from contextvars import ContextVar
import json
import logging
import os
import re
from threading import Lock
from typing import Literal, TypedDict

from dotenv import load_dotenv
from duckduckgo_search import DDGS
from google import genai
from google.genai import types
from langchain_core.documents import Document
from langchain_core.runnables import RunnableConfig
from langchain_groq import ChatGroq
from langgraph.graph import END, START, StateGraph
from qdrant_client import QdrantClient, models

from src.rag.analytics_tool import run_analytical_query
from src.rag.config import settings
from src.rag.embeddings import get_dense_embedding, get_sparse_embedding
from src.rag.groq import invoke_groq_with_rotation
from src.rag.query_processor import analyze_and_route_query
from src.rag.qdrant_compat import build_qdrant_client
from src.rag.reranker import CrossEncoderReranker, lost_in_the_middle_reorder
from src.rag.schemas import QueryIntelligence
from src.observability import trace_rag_step


load_dotenv(override=False)
logger = logging.getLogger(__name__)
_LAST_RAG_ROUTE: ContextVar[str | None] = ContextVar("startuplens_last_rag_route", default=None)
_LAST_RAG_RETRIEVED_NAMES: ContextVar[tuple[str, ...]] = ContextVar("startuplens_last_rag_retrieved_names", default=())
_LAST_RAG_CITATION_IDS: ContextVar[tuple[str, ...]] = ContextVar("startuplens_last_rag_citation_ids", default=())
_LAST_RAG_ANALYTICS: ContextVar[dict | None] = ContextVar("startuplens_last_rag_analytics", default=None)


class RAGState(TypedDict):
    query: str
    query_intel: QueryIntelligence
    analytics_result: dict | None
    candidates: list[dict]
    reranked_docs: list[dict]
    confidence_score: float
    confidence_tier: Literal["HIGH", "MEDIUM", "LOW"]
    web_results: list[dict]
    final_response: dict


_RISK_CATEGORIES = (
    "Giants", "No Budget", "Competition", "Poor Market Fit",
    "Acquisition Stagnation", "High Operational Costs", "Platform Dependency",
    "Monetization Failure", "Niche Limits", "Execution Flaws", "Trend Shifts",
    "Toxicity/Trust Issues", "Regulatory Pressure", "Overhype",
)
_STARTUP_RESPONSE_KEYS = (
    "name", "sector", "years_of_operation", "product_type", "cash_burned", "peak_funding",
    "funding", "total_funding", "funding_usd", "how_much_raised_raw", "failure_analysis",
    "failure_reasons", "cause", "summary", "learnings", "primary_trap", "mitigation_steps", "source", "hybrid_score",
    "similarity_score", "score", "similarity_percentage", "matched_features", "different_features",
)
_SYNTHESIS_RESPONSE_KEYS = (
    "competitor_summary", "historical_failure_patterns", "market_saturation_analysis",
    "opportunity_analysis", "risk_analysis", "recommendation", "contrarian_take",
)

_RERANKER: CrossEncoderReranker | None = None
_QDRANT_CLIENT: QdrantClient | None = None
_QDRANT_CLIENT_LOCK = Lock()


def _is_groq_key_or_quota_error(error: Exception) -> bool:
    message = str(error).upper()
    return any(term in message for term in ("401", "429", "RATE LIMIT", "QUOTA", "INVALID_API_KEY", "RESOURCE_EXHAUSTED"))


def robust_parse_json(text: str) -> dict:
    """Extract the outer JSON object from an LLM response."""
    text = (text or "").strip()
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        return {}
    try:
        value = json.loads(text[start:end + 1])
        return value if isinstance(value, dict) else {}
    except (json.JSONDecodeError, TypeError):
        return {}


def _groq_client(api_key: str, *, temperature: float) -> ChatGroq:
    return ChatGroq(
        model=settings.GENERATOR_MODEL_NAME,
        temperature=temperature,
        groq_api_key=api_key,
        max_retries=0,
    )


def invoke_groq(prompt_or_messages, api_key: str | None = None, *, temperature: float = 0.0):
    """Compatibility wrapper for call sites that need a Groq response directly."""
    return invoke_groq_with_rotation(
        lambda current_key: _groq_client(current_key, temperature=temperature),
        prompt_or_messages,
        api_key=api_key,
    )


def _make_qdrant_client() -> QdrantClient:
    global _QDRANT_CLIENT
    with _QDRANT_CLIENT_LOCK:
        if _QDRANT_CLIENT is None:
            _QDRANT_CLIENT = build_qdrant_client(settings.QDRANT_PATH, settings.QDRANT_URL)
        return _QDRANT_CLIENT


def _close_qdrant_client() -> None:
    global _QDRANT_CLIENT
    with _QDRANT_CLIENT_LOCK:
        client = _QDRANT_CLIENT
        _QDRANT_CLIENT = None
    if client is not None:
        try:
            client.close()
        except Exception:
            logger.exception("Failed to close shared Qdrant client during shutdown")


atexit.register(_close_qdrant_client)


def _qdrant_filter(filters: dict | None) -> models.Filter:
    must = [
        models.FieldCondition(
            key="is_thin_record",
            match=models.MatchValue(value=False),
        )
    ]
    filters = filters or {}

    sector = filters.get("sector")
    if sector:
        values = sector if isinstance(sector, list) else [sector]
        if len(values) == 1:
            must.append(models.FieldCondition(key="sector", match=models.MatchValue(value=values[0])))
        else:
            must.append(models.FieldCondition(key="sector", match=models.MatchAny(any=values)))

    failure_reasons = filters.get("failure_reasons") or []
    if isinstance(failure_reasons, str):
        failure_reasons = [failure_reasons]
    if failure_reasons:
        must.append(models.FieldCondition(
            key="failure_reasons",
            match=models.MatchAny(any=failure_reasons),
        ))

    lower = filters.get("min_funding_usd")
    upper = filters.get("max_funding_usd")
    if lower is not None or upper is not None:
        must.append(models.FieldCondition(
            key="funding_usd",
            range=models.Range(gte=lower, lte=upper),
        ))
    return models.Filter(must=must)


def _normalize_payload(point) -> tuple[str, dict, str]:
    payload = point.payload or {}
    metadata = payload.get("metadata") if isinstance(payload.get("metadata"), dict) else {}
    record = dict(metadata)
    for key, value in payload.items():
        if key not in {"metadata", "page_content"} and key not in record:
            record[key] = value
    point_id = str(point.id)
    record["point_id"] = point_id
    record.setdefault("name", "")
    page_content = payload.get("page_content") or record.get("serialized_text") or ""
    return point_id, record, str(page_content)


def _query_variants(intelligence: QueryIntelligence) -> list[str]:
    variants = [intelligence.cleaned_query, intelligence.canonical_concept, *intelligence.sub_queries]
    return list(dict.fromkeys(value.strip() for value in variants if value and value.strip()))[:4]


def _retrieve_variants(client: QdrantClient, variants: list[str], query_filter: models.Filter) -> list[dict]:
    deduplicated: dict[str, dict] = {}
    for query in variants:
        dense_vec = get_dense_embedding(query)
        sparse_vec = get_sparse_embedding(query)
        response = client.query_points(
            collection_name=settings.COLLECTION_NAME,
            prefetch=[
                models.Prefetch(
                    query=dense_vec,
                    using="dense",
                    filter=query_filter,
                    limit=settings.PREFETCH_LIMIT,
                ),
                models.Prefetch(
                    query=sparse_vec,
                    using="sparse",
                    filter=query_filter,
                    limit=settings.PREFETCH_LIMIT,
                ),
            ],
            query=models.FusionQuery(fusion=models.Fusion.RRF),
            limit=settings.RRF_TOP_K,
            with_payload=True,
            with_vectors=False,
        )
        for point in response.points:
            point_id, metadata, page_content = _normalize_payload(point)
            name_key = str(metadata.get("name", "")).strip().casefold()
            dedupe_key = name_key or str(metadata.get("parent_point_id") or point_id)
            candidate = {
                "name": metadata.get("name", ""),
                "parent_point_id": metadata.get("parent_point_id"),
                "point_id": point_id,
                "score": float(point.score or 0.0),
                "metadata": metadata,
                "page_content": page_content,
            }
            previous = deduplicated.get(dedupe_key)
            if previous is None or candidate["score"] > previous["score"]:
                deduplicated[dedupe_key] = candidate

    return sorted(deduplicated.values(), key=lambda item: item["score"], reverse=True)[:settings.RRF_TOP_K]


@trace_rag_step("rag.preprocess_and_route", span_kind="CHAIN")
def preprocess_and_route(state: RAGState) -> dict:
    intelligence = analyze_and_route_query(state["query"])
    return {"query_intel": intelligence}


@trace_rag_step("rag.execute_analytics", span_kind="TOOL")
def execute_analytics(state: RAGState) -> dict:
    return {"analytics_result": run_analytical_query(state["query"])}


@trace_rag_step("rag.hybrid_retrieve", span_kind="RETRIEVER")
def hybrid_retrieve(state: RAGState) -> dict:
    intelligence = state["query_intel"]
    variants = _query_variants(intelligence)
    try:
        client = _make_qdrant_client()
        strict_filter = _qdrant_filter(intelligence.extracted_filters)
        candidates = _retrieve_variants(client, variants, strict_filter)
        if intelligence.extracted_filters and len(candidates) < 5:
            # Retry once with only the invariant thin-record exclusion.
            relaxed_candidates = _retrieve_variants(client, variants, _qdrant_filter({}))
            by_name = {
                (str(candidate.get("name") or candidate.get("parent_point_id") or candidate["point_id"]).casefold()): candidate
                for candidate in candidates
            }
            for candidate in relaxed_candidates:
                key = str(candidate.get("name") or candidate.get("parent_point_id") or candidate["point_id"]).casefold()
                if key not in by_name or candidate["score"] > by_name[key]["score"]:
                    by_name[key] = candidate
            candidates = sorted(by_name.values(), key=lambda item: item["score"], reverse=True)[:settings.RRF_TOP_K]
        return {"candidates": candidates}
    except Exception as error:
        logger.error("Hybrid Qdrant retrieval failed (%s)", type(error).__name__)
        return {"candidates": []}


@trace_rag_step("rag.rerank_and_grade", span_kind="RERANKER")
def rerank_and_grade(state: RAGState) -> dict:
    global _RERANKER
    candidates = state["candidates"][:settings.RRF_TOP_K]
    if not candidates:
        return {"reranked_docs": [], "confidence_score": 0.0, "confidence_tier": "LOW"}
    try:
        if _RERANKER is None:
            _RERANKER = CrossEncoderReranker()
        documents = [
            Document(page_content=item["page_content"], metadata=item["metadata"])
            for item in candidates
        ]
        scored = _RERANKER.rerank(
            state["query_intel"].canonical_concept or state["query_intel"].cleaned_query,
            documents,
            top_k=settings.FINAL_TOP_K,
        )
        candidate_by_id = {item["point_id"]: item for item in candidates}
        scored_items = []
        for score, document in scored:
            point_id = str(document.metadata.get("point_id", ""))
            item = candidate_by_id.get(point_id)
            if item is not None:
                scored_items.append({**item, "cross_encoder_score": float(score), "doc": document})

        reordered_docs = lost_in_the_middle_reorder([item["doc"] for item in scored_items])
        scored_by_id = {str(item["doc"].metadata.get("point_id", "")): item for item in scored_items}
        reordered = [
            scored_by_id[str(document.metadata.get("point_id", ""))]
            for document in reordered_docs
            if str(document.metadata.get("point_id", "")) in scored_by_id
        ]
        confidence = float(_RERANKER.confidence_score)
        if confidence >= settings.HIGH_CONFIDENCE_THRESHOLD:
            tier: Literal["HIGH", "MEDIUM", "LOW"] = "HIGH"
        elif confidence >= settings.MEDIUM_CONFIDENCE_THRESHOLD:
            tier = "MEDIUM"
        else:
            tier = "LOW"
        return {"reranked_docs": reordered, "confidence_score": confidence, "confidence_tier": tier}
    except Exception as error:
        logger.error("Cross-encoder reranking failed (%s)", type(error).__name__)
        return {"reranked_docs": [], "confidence_score": 0.0, "confidence_tier": "LOW"}


def _api_key(config: dict | None) -> str | None:
    if not config:
        return None
    return (config.get("configurable") or {}).get("groq_api_key")


def _is_google_search_rate_limited(error: Exception) -> bool:
    response = getattr(error, "response", None)
    status = (
        getattr(error, "status_code", None)
        or getattr(error, "code", None)
        or getattr(response, "status_code", None)
    )
    message = f"{status or ''} {error}".upper()
    return str(status) == "429" or any(
        marker in message
        for marker in ("RESOURCE_EXHAUSTED", "RATE LIMIT", "QUOTA EXCEEDED", "HTTP 429", "429 TOO MANY")
    )


def _web_search(query: str, api_key: str | None, intelligence: QueryIntelligence, local_records: list[dict]) -> dict:
    google_keys = os.environ.get("GOOGLE_API_KEYS", "") or os.environ.get("GOOGLE_API_KEY", "")
    keys = [key.strip() for key in google_keys.split(",") if key.strip()]
    local_context = "\n".join(
        f"{item.get('name')} ({item.get('sector')}): {item.get('failure_analysis')}"
        for item in local_records[:3]
    ) or "None"

    for index, key in enumerate(keys):
        try:
            prompt = f"""Use Google Search to find up to 3 real failed startups relevant to this query.
Return only JSON with keys startups and summary. Each startup must contain name, sector, product_type,
cash_burned, years_of_operation, failure_analysis, learnings, and source (a direct URL). Cite claims with URLs.
Never invent startup names or unsupported failure details.

Query: {query}
Canonical concept: {intelligence.canonical_concept}
Industry: {intelligence.industry}
Local context: {local_context}
"""
            # Keep a private client for this call. Do not close a shared HTTP
            # transport that another concurrent graph task may still be using.
            google_client = genai.Client(api_key=key)
            response = google_client.models.generate_content(
                model="gemini-2.5-flash",
                contents=prompt,
                config=types.GenerateContentConfig(temperature=0.2, tools=[{"google_search": {}}]),
            )
            parsed = robust_parse_json(response.text or "")
            if parsed.get("startups"):
                return parsed
        except Exception as error:
            if _is_google_search_rate_limited(error):
                logger.info(
                    "Google Search grounding quota exhausted; switching directly to DuckDuckGo fallback"
                )
                break
            logger.warning("Google Search grounding attempt %s failed (%s)", index + 1, type(error).__name__)

    search_results = []
    try:
        with DDGS() as ddgs:
            for result in ddgs.text(f"failed {query} startup post-mortem", max_results=5):
                search_results.append({
                    "title": result.get("title", ""),
                    "snippet": result.get("body", ""),
                    "url": result.get("href", ""),
                })
    except Exception as error:
        logger.warning("DuckDuckGo fallback failed (%s)", type(error).__name__)

    if not api_key:
        return {"startups": [], "summary": "No web search results could be grounded because no Groq key is available."}
    prompt = f"""From only these search results, identify up to three real failed startups and explain the evidence.
Return strict JSON with startups (each: name, sector, product_type, cash_burned, years_of_operation,
failure_analysis, learnings, source) and summary. Cite the result URLs; if evidence is missing, say so.
User query: {query}
Search results: {json.dumps(search_results, ensure_ascii=False)}
"""
    response = invoke_groq(prompt, api_key, temperature=0.0)
    parsed = robust_parse_json(str(response.content))
    if not parsed:
        return {"startups": [], "summary": "Web search returned no parseable grounded results."}
    return parsed


@trace_rag_step("rag.web_fallback", span_kind="RETRIEVER")
def web_fallback(state: RAGState, config: RunnableConfig | None = None) -> dict:
    local = [
        {
            "name": item.get("name"),
            "sector": item["metadata"].get("sector", ""),
            "failure_analysis": item["metadata"].get("why_they_failed", item["metadata"].get("failure_analysis", "")),
        }
        for item in state["reranked_docs"][:3]
    ]
    found = _web_search(state["query_intel"].cleaned_query, _api_key(config), state["query_intel"], local)
    results = []
    for index, item in enumerate(found.get("startups", [])[:3], start=1):
        item = dict(item)
        item["citation_id"] = f"WEB-{index}"
        item.setdefault("name", f"Web result {index}")
        item.setdefault("sector", "N/A")
        item.setdefault("years_of_operation", "N/A")
        item.setdefault("product_type", "N/A")
        item.setdefault("cash_burned", item.get("funding") or item.get("total_funding") or item.get("peak_funding") or "N/A")
        item.setdefault("peak_funding", item.get("funding") or item.get("total_funding") or "N/A")
        item.setdefault("failure_analysis", "No grounded failure details were returned.")
        item.setdefault("learnings", "")
        item.setdefault("hybrid_score", 0.0)
        item.setdefault("similarity_score", item.get("score", item.get("hybrid_score", 0)))
        item.setdefault("similarity_percentage", 0)
        item.setdefault("matched_features", [])
        item.setdefault("different_features", [])
        item["source"] = f"[WEB-{index}] {item.get('source') or 'URL unavailable'}"
        item["citation"] = item["source"]
        results.append(item)
    return {"web_results": results}


def _format_local(item: dict, index: int) -> dict:
    metadata = item["metadata"]
    return {
        "name": item.get("name") or metadata.get("name", "N/A"),
        "sector": metadata.get("sector", "N/A"),
        "years_of_operation": metadata.get("years_of_operation", "N/A"),
        "product_type": metadata.get("what_they_did", metadata.get("product_type", "N/A")),
        "cash_burned": metadata.get("cash_burned") or metadata.get("funding") or metadata.get("total_funding") or metadata.get("how_much_raised_raw") or metadata.get("funding_usd") or "N/A",
        "peak_funding": metadata.get("peak_funding") or metadata.get("funding") or metadata.get("total_funding") or metadata.get("how_much_raised_raw") or metadata.get("funding_usd") or "N/A",
        "failure_analysis": metadata.get("failure_analysis") or metadata.get("why_they_failed") or metadata.get("failure_reasons") or "N/A",
        "learnings": metadata.get("learnings", metadata.get("takeaway", "N/A")),
        "source": f"{metadata.get('source_file', metadata.get('source', 'Startup dataset'))} (Tabular Dataset)",
        "hybrid_score": float(item.get("cross_encoder_score", 0.0)),
        "similarity_score": float(item.get("cross_encoder_score", 0.0)),
        "citation_id": f"DOC-{index}",
        "failure_reasons": metadata.get("failure_reasons", []),
    }


def _similarity_explanations(query: str, startups: list[dict], api_key: str | None) -> list[dict]:
    if not startups or not api_key:
        return []
    prompt = f"""Compare this startup idea with the supplied historical examples. Return JSON only:
{{"explanations":[{{"name":"...","similarity_percentage":50,"matched_features":[],"different_features":[]}}]}}
Use only the supplied fields. Query: {query}
Examples: {json.dumps(startups, ensure_ascii=False)}
"""
    try:
        response = invoke_groq(prompt, api_key, temperature=0.0)
        return robust_parse_json(str(response.content)).get("explanations", [])
    except Exception as error:
        if _is_groq_key_or_quota_error(error):
            raise
        logger.warning("Similarity explanation generation failed (%s)", type(error).__name__)
        return []


def _risk_graph(records: list[dict]) -> dict:
    counts = {name: 0 for name in _RISK_CATEGORIES}
    total = 0
    for record in records:
        reasons = record.get("failure_reasons") or []
        if isinstance(reasons, str):
            try:
                reasons = json.loads(reasons)
            except json.JSONDecodeError:
                reasons = [reasons]
        for reason in reasons:
            normalized = str(reason).casefold()
            matched = next((name for name in _RISK_CATEGORIES if name.casefold() == normalized), None)
            if matched:
                counts[matched] += 1
                total += 1
    if total == 0:
        return {"clusters": {}, "summary": "No tagged failure reasons were present in the matched records."}
    clusters = {name: round(count * 100 / total) for name, count in counts.items() if count}
    delta = 100 - sum(clusters.values())
    if delta and clusters:
        clusters[next(iter(clusters))] += delta
    return {
        "clusters": clusters,
        "summary": f"Failure-category percentages aggregated from {total} tags across matched historical startups.",
    }


def _default_synthesis() -> dict:
    return {
        "competitor_summary": "No historical competitor summary was generated.",
        "historical_failure_patterns": "No failure pattern summary was generated.",
        "market_saturation_analysis": "Market saturation is inconclusive from the available context.",
        "opportunity_analysis": "No distinct whitespace opportunity was established.",
        "risk_analysis": "Review the cited records and analytics before drawing a conclusion.",
        "recommendation": "Validate the key assumptions with customers and measurable pilots.",
        "contrarian_take": {"consensus": "Insufficient evidence for a consensus view.", "reality": "Insufficient evidence for a contrarian conclusion."},
    }


def _normalize_failure_card(startup: dict) -> dict:
    card = dict(startup)
    funding = next((
        str(card[key]).strip() for key in (
            "cash_burned", "funding", "total_funding", "peak_funding", "funding_usd", "how_much_raised_raw"
        ) if card.get(key) not in (None, "", "N/A", "n/a")
    ), "N/A")
    card["cash_burned"] = funding
    peak_funding = next((
        str(card[key]).strip() for key in (
            "peak_funding", "funding", "total_funding", "funding_usd", "how_much_raised_raw"
        ) if card.get(key) not in (None, "", "N/A", "n/a")
    ), "N/A")
    card["peak_funding"] = peak_funding
    failure = next((
        card.get(key) for key in ("failure_analysis", "failure_reasons", "cause", "summary")
        if card.get(key) not in (None, "", "N/A", "n/a", "No grounded failure details were returned.")
    ), None)
    if isinstance(failure, list):
        failure = [str(value).strip() for value in failure if str(value).strip()]
        card["failure_analysis"] = failure or ["No grounded failure details were returned."]
    else:
        card["failure_analysis"] = str(failure).strip() if failure else "No grounded failure details were returned."
    try:
        similarity = float(card.get("similarity_percentage") or 0)
    except (TypeError, ValueError):
        similarity = 0
    if not similarity:
        score = card.get("similarity_score", card.get("score", card.get("hybrid_score", 0)))
        try:
            similarity = round(float(score) * 100)
        except (TypeError, ValueError):
            similarity = 1
    card["similarity_percentage"] = max(1, min(99, round(similarity)))
    return card


def _normalize_contrarian_take(candidate: object, startups: list[dict]) -> dict[str, str]:
    reasons = []
    for startup in startups:
        failure = startup.get("failure_analysis") or startup.get("failure_reasons") or []
        reasons.extend(failure if isinstance(failure, list) else [failure])
    evidence = "; ".join(dict.fromkeys(str(reason).strip() for reason in reasons if str(reason).strip()))
    if isinstance(candidate, dict):
        strategic = str(candidate.get("strategic_risk") or candidate.get("consensus") or "").strip()
        empirical = str(candidate.get("empirical_reality") or candidate.get("reality") or "").strip()
    elif isinstance(candidate, str):
        strategic, empirical = "", candidate.strip()
    else:
        strategic, empirical = "", ""
    placeholders = ("insufficient evidence", "data unavailable", "n/a")
    if any(term in strategic.casefold() for term in placeholders):
        strategic = ""
    if any(term in empirical.casefold() for term in placeholders):
        empirical = ""
    return {
        "strategic_risk": strategic or (
            f"Retrieved failure records repeatedly cite: {evidence[:500]}" if evidence
            else "The retrieved records do not establish a specific strategic risk; validate key assumptions before scaling."
        ),
        "empirical_reality": empirical or (
            f"The matched post-mortems document these outcomes: {evidence[:500]}" if evidence
            else "The available historical records are too limited to establish a contrarian conclusion."
        ),
    }


@trace_rag_step("rag.synthesize_grounded", span_kind="CHAIN")
def synthesize_grounded(state: RAGState, config: RunnableConfig | None = None) -> dict:
    api_key = _api_key(config)
    local_all = [_format_local(item, index) for index, item in enumerate(state["reranked_docs"], start=1)]
    local_for_cards = local_all[:3]
    web_results = state["web_results"]
    if state["confidence_tier"] == "HIGH" and not web_results:
        startup_cards = local_for_cards
    else:
        startup_cards = local_for_cards[:2] + web_results[:1]
    explanations = _similarity_explanations(state["query_intel"].cleaned_query, local_for_cards, api_key)
    explanation_map = {str(item.get("name", "")).casefold(): item for item in explanations}
    for startup in startup_cards:
        explanation = explanation_map.get(str(startup.get("name", "")).casefold(), {})
        percentage = explanation.get("similarity_percentage", startup.get("similarity_percentage", 0))
        try:
            percentage_value = float(percentage or 0)
        except (TypeError, ValueError):
            percentage_value = 0
        if not percentage_value:
            score = explanation.get("similarity_score", explanation.get("score", startup.get("similarity_score", startup.get("hybrid_score", 0))))
            try:
                percentage_value = round(float(score) * 100)
            except (TypeError, ValueError):
                percentage_value = 1
        try:
            percentage_value = round(percentage_value)
        except (TypeError, ValueError):
            percentage_value = 1
        startup["similarity_percentage"] = max(1, min(99, percentage_value))
        startup["matched_features"] = explanation.get("matched_features", [])
        startup["different_features"] = explanation.get("different_features", [])

    docs_context = "\n\n".join(
        f"[DOC-{index}: {item['name']}]\nSector: {item['sector']}\nProduct: {item['product_type']}\n"
        f"Failure: {item['failure_analysis']}\nLearning: {item['learnings']}\n"
        f"Failure reasons: {', '.join(item.get('failure_reasons') or [])}"
        for index, item in enumerate(local_all, start=1)
    ) or "No local records retrieved."
    web_context = "\n\n".join(
        f"[{item['citation_id']}: {item.get('name', 'Web result')}]\n{item.get('sector', '')}\n"
        f"{item.get('product_type', '')}\n{item.get('failure_analysis', '')}\nSource: {item.get('source', '')}"
        for item in web_results
    ) or "No web results retrieved."
    analytics = state["analytics_result"]
    analytics_context = json.dumps(analytics, ensure_ascii=False, default=str) if analytics else "No aggregate query was run."
    risk_graph = _risk_graph([item["metadata"] for item in state["reranked_docs"]])
    score = float(state["confidence_score"])
    confidence = state["confidence_tier"].title()
    is_fallback = bool(web_results)
    summary = analytics.get("summary", "") if analytics else ""
    synthesis = _default_synthesis()

    prompt = f"""You are a careful startup failure analyst. Ground every factual claim in the context below.
Use exact local citation tags such as [DOC-1: Company] and web citation tags such as [WEB-1].
Do not invent companies, amounts, events, dates, or causal claims. If evidence is missing, say so.
Use the SQL analytics result for aggregate questions; do not recalculate aggregates from sampled cases.

Return only a JSON object with exactly these top-level keys:
startups, summary, is_fallback, confidence_level, hybrid_score, risk_graph, synthesis, local_references.
Each startup object must contain name, sector, years_of_operation, product_type, cash_burned, peak_funding,
failure_analysis, learnings, source, hybrid_score, similarity_percentage, matched_features, different_features,
primary_trap, and exactly three concise mitigation_steps. Infer the primary trap only from the supplied failure
evidence. Make the mitigation steps practical guardrails tailored to the user query and failure mode; these are
recommendations, not claims about the historical company. If the evidence is unclear, use "Unclear from sources"
as the trap and still provide three cautious, testable guardrails.
Synthesis must contain competitor_summary, historical_failure_patterns, market_saturation_analysis,
opportunity_analysis, risk_analysis, recommendation, and contrarian_take with consensus and reality.
Risk_graph must contain clusters and summary. Keep the supplied retrieved startup fields accurate.

User query: {state['query_intel'].cleaned_query}
Canonical concept: {state['query_intel'].canonical_concept}
Confidence: {confidence} ({score:.4f})
SQL analytics result: {analytics_context}
Local records:
{docs_context}
Web records:
{web_context}
Computed failure-category clusters: {json.dumps(risk_graph)}
Return no more than 3 startup cards.
"""

    try:
        response = invoke_groq(prompt, api_key, temperature=0.1)
        generated = robust_parse_json(str(response.content))
        generated_cards = generated.get("startups")
        if isinstance(generated_cards, list):
            generated_by_name = {
                str(item.get("name", "")).casefold(): item
                for item in generated_cards
                if isinstance(item, dict) and item.get("name")
            }
            for startup in startup_cards:
                playbook = generated_by_name.get(str(startup.get("name", "")).casefold(), {})
                if playbook.get("primary_trap"):
                    startup["primary_trap"] = playbook["primary_trap"]
                if isinstance(playbook.get("mitigation_steps"), list):
                    startup["mitigation_steps"] = playbook["mitigation_steps"]
        if analytics is None and isinstance(generated.get("summary"), str) and generated["summary"].strip():
            summary = generated["summary"].strip()
        if isinstance(generated.get("synthesis"), dict):
            synthesis.update({
                key: value
                for key, value in generated["synthesis"].items()
                if key in _SYNTHESIS_RESPONSE_KEYS
            })
            if not isinstance(synthesis.get("contrarian_take"), dict):
                synthesis["contrarian_take"] = _default_synthesis()["contrarian_take"]
            else:
                synthesis["contrarian_take"] = {
                    **_default_synthesis()["contrarian_take"],
                    **{
                        key: value
                        for key, value in synthesis["contrarian_take"].items()
                        if key in {"consensus", "reality"}
                    },
                }
        if not isinstance(generated.get("risk_graph"), dict):
            generated["risk_graph"] = risk_graph
    except Exception as error:
        if _is_groq_key_or_quota_error(error):
            raise
        logger.warning("Grounded synthesis failed (%s)", type(error).__name__)
        if not summary:
            summary = "Retrieved evidence was insufficient to produce a grounded summary."

    if not summary:
        summary = "No matching historical startup records were found."
    normalized_startups = [_normalize_failure_card(item) for item in startup_cards[:3]]
    normalized_local = [_normalize_failure_card(item) for item in local_for_cards[:3]]
    contrarian_take = _normalize_contrarian_take(synthesis.get("contrarian_take"), normalized_startups)
    previous_contrarian = synthesis.get("contrarian_take")
    synthesis["contrarian_take"] = {
        **(previous_contrarian if isinstance(previous_contrarian, dict) else {}),
        **contrarian_take,
    }
    final_response = {
        "startups": [
            {key: startup.get(key) for key in _STARTUP_RESPONSE_KEYS}
            for startup in normalized_startups
        ],
        "summary": summary,
        "is_fallback": is_fallback,
        "confidence_level": confidence,
        "hybrid_score": score,
        "risk_graph": risk_graph,
        "synthesis": synthesis,
        "contrarian_take": contrarian_take,
        "local_references": [
            {key: startup.get(key) for key in _STARTUP_RESPONSE_KEYS}
            for startup in normalized_local
        ],
    }
    return {"final_response": final_response}


def _after_route(state: RAGState) -> str:
    route = state["query_intel"].route
    if route == "sql_analytics":
        return "execute_analytics"
    if route == "web_fallback":
        return "web_fallback"
    return "hybrid_retrieve"


def _after_grade(state: RAGState) -> str:
    if state["query_intel"].route == "web_fallback" or state["confidence_tier"] in {"MEDIUM", "LOW"}:
        return "web_fallback"
    return "synthesize_grounded"


def build_rag_graph():
    graph = StateGraph(RAGState)
    graph.add_node("preprocess_and_route", preprocess_and_route)
    graph.add_node("execute_analytics", execute_analytics)
    graph.add_node("hybrid_retrieve", hybrid_retrieve)
    graph.add_node("rerank_and_grade", rerank_and_grade)
    graph.add_node("web_fallback", web_fallback)
    graph.add_node("synthesize_grounded", synthesize_grounded)

    graph.add_edge(START, "preprocess_and_route")
    graph.add_conditional_edges(
        "preprocess_and_route",
        _after_route,
        {
            "execute_analytics": "execute_analytics",
            "web_fallback": "web_fallback",
            "hybrid_retrieve": "hybrid_retrieve",
        },
    )
    graph.add_edge("execute_analytics", "synthesize_grounded")
    graph.add_edge("hybrid_retrieve", "rerank_and_grade")
    graph.add_conditional_edges(
        "rerank_and_grade",
        _after_grade,
        {"web_fallback": "web_fallback", "synthesize_grounded": "synthesize_grounded"},
    )
    graph.add_edge("web_fallback", "synthesize_grounded")
    graph.add_edge("synthesize_grounded", END)
    return graph.compile()


rag_graph = build_rag_graph()


def _initial_state(query: str) -> RAGState:
    return {
        "query": query,
        "query_intel": QueryIntelligence(cleaned_query=query),
        "analytics_result": None,
        "candidates": [],
        "reranked_docs": [],
        "confidence_score": 0.0,
        "confidence_tier": "LOW",
        "web_results": [],
        "final_response": {},
    }


async def aget_failed_startups_info(
    query: str,
    groq_api_key: str | None = None,
    *,
    include_eval_meta: bool = False,
) -> dict:
    """Asynchronously invoke CRAG; optionally return route metadata for evaluation only."""
    _LAST_RAG_ROUTE.set(None)
    _LAST_RAG_RETRIEVED_NAMES.set(())
    _LAST_RAG_CITATION_IDS.set(())
    _LAST_RAG_ANALYTICS.set(None)
    config = {"configurable": {"groq_api_key": groq_api_key}} if groq_api_key else None
    try:
        result = await rag_graph.ainvoke(_initial_state(query), config=config)
        intelligence = result.get("query_intel")
        if intelligence is not None:
            _LAST_RAG_ROUTE.set(intelligence.route)
        retrieved_names = [
            str(item.get("name", ""))
            for item in result.get("reranked_docs", [])
            if item.get("name")
        ]
        analytics_result = result.get("analytics_result") or {}
        _LAST_RAG_ANALYTICS.set(analytics_result if isinstance(analytics_result, dict) else None)
        analytics_rows = analytics_result.get("rows", []) if isinstance(analytics_result, dict) else []
        retrieved_names.extend(
            str(row.get("name", "")) for row in analytics_rows
            if isinstance(row, dict) and row.get("name")
        )
        # Keep ordering while avoiding duplicate names from contextual retrieval + SQL.
        _LAST_RAG_RETRIEVED_NAMES.set(tuple(dict.fromkeys(retrieved_names)))
        citation_ids = [f"DOC-{index}" for index, _ in enumerate(result.get("reranked_docs", []), start=1)]
        citation_ids.extend(f"WEB-{index}" for index, _ in enumerate(result.get("web_results", []), start=1))
        _LAST_RAG_CITATION_IDS.set(tuple(citation_ids))
        response = result.get("final_response", {})
        if include_eval_meta:
            response = dict(response)
            response["_eval_meta"] = {"route": intelligence.route if intelligence is not None else None}
        return response
    except Exception as error:
        if _is_groq_key_or_quota_error(error):
            return {"_groq_retryable_error": "Groq API key failed or rate limit was reached"}
        logger.error("CRAG graph failed (%s)", type(error).__name__)
        return {
            "startups": [],
            "summary": "Data processing error while retrieving startup records.",
            "is_fallback": True,
            "confidence_level": "Low",
            "hybrid_score": 0.0,
            "risk_graph": {"clusters": {}, "summary": "Retrieval failed."},
            "synthesis": _default_synthesis(),
            "local_references": [],
        }


def get_failed_startups_info(query: str, groq_api_key: str | None = None) -> dict:
    """Synchronous compatibility entrypoint used by the existing Flask server."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(aget_failed_startups_info(query, groq_api_key))

    config = {"configurable": {"groq_api_key": groq_api_key}} if groq_api_key else None
    try:
        result = rag_graph.invoke(_initial_state(query), config=config)
        intelligence = result.get("query_intel")
        if intelligence is not None:
            _LAST_RAG_ROUTE.set(intelligence.route)
        return result.get("final_response", {})
    except Exception as error:
        if _is_groq_key_or_quota_error(error):
            return {"_groq_retryable_error": "Groq API key failed or rate limit was reached"}
        logger.error("CRAG graph failed (%s)", type(error).__name__)
        return {
            "startups": [],
            "summary": "Data processing error while retrieving startup records.",
            "is_fallback": True,
            "confidence_level": "Low",
            "hybrid_score": 0.0,
            "risk_graph": {"clusters": {}, "summary": "Retrieval failed."},
            "synthesis": _default_synthesis(),
            "local_references": [],
        }


def get_last_rag_route() -> str | None:
    """Return the route selected in the current async context (used by eval tooling)."""
    return _LAST_RAG_ROUTE.get()


def get_last_rag_run_metadata() -> dict:
    """Expose per-call graph metadata to the evaluator without changing API JSON."""
    route = _LAST_RAG_ROUTE.get()
    return {
        "route": route,
        "_eval_meta": {"route": route},
        "retrieved_names": list(_LAST_RAG_RETRIEVED_NAMES.get()),
        "citation_ids": list(_LAST_RAG_CITATION_IDS.get()),
        "analytics_result": _LAST_RAG_ANALYTICS.get(),
    }
