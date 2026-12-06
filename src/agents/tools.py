"""Tools used by the StartupLens market-validation agent graph."""

from __future__ import annotations

import json
import os
import re

from google import genai
from google.genai import types
from langchain_groq import ChatGroq

from src.agents.schemas import MarketSizing, ResearchOutput
from src.rag.config import settings
from src.rag.groq import get_groq_api_keys, invoke_groq_with_rotation


def _get_google_api_keys(custom_api_key: str | None = None) -> list[str]:
    candidates: list[str] = []
    if custom_api_key:
        candidates.extend(custom_api_key.split(","))
    candidates.extend((os.getenv("GOOGLE_API_KEYS") or "").split(","))
    candidates.extend((os.getenv("GOOGLE_API_KEY") or "").split(","))
    return list(dict.fromkeys(key.strip() for key in candidates if key.strip()))


def _invoke_gemini_pool(
    prompt: str,
    custom_api_key: str | None,
    temperature: float,
    use_google_search: bool,
) -> str:
    keys = _get_google_api_keys(custom_api_key)
    last_error = "No Google API keys are configured"
    for key in keys:
        try:
            client = genai.Client(api_key=key)
            config_values: dict = {"temperature": temperature}
            if use_google_search:
                config_values["tools"] = [{"google_search": {}}]
            response = client.models.generate_content(
                model="gemini-2.5-flash",
                contents=prompt,
                config=types.GenerateContentConfig(**config_values),
            )
            if response.text:
                return response.text
            last_error = "Gemini returned an empty response"
        except Exception as error:
            last_error = f"Gemini key ending {key[-4:]} failed: {error}"
    raise RuntimeError(last_error)


def invoke_llm_groq_first(
    prompt: str,
    custom_api_key: str | None = None,
    temperature: float = 0.2,
    use_google_search: bool = False,
) -> str:
    """Try the complete Groq key/model pool first, then rotate through Gemini keys."""
    groq_keys = get_groq_api_keys()
    groq_errors: list[str] = []
    if groq_keys:
        from src.rag.retriever import invoke_groq

        try:
            response = invoke_groq(prompt, temperature=temperature)
            return str(response.content)
        except Exception as error:
            groq_errors.append(f"{settings.GENERATOR_MODEL_NAME}: {error}")

        alternate_models = list(dict.fromkeys((
            "openai/gpt-oss-120b",
            "qwen/qwen3.8-27b",
        )))
        for model_name in alternate_models:
            if model_name == settings.GENERATOR_MODEL_NAME:
                continue

            def build(current_key: str, selected_model: str = model_name):
                return ChatGroq(
                    model=selected_model,
                    temperature=temperature,
                    timeout=45,
                    max_retries=0,
                    groq_api_key=current_key,
                )

            try:
                response = invoke_groq_with_rotation(build, prompt, api_keys=groq_keys)
                return str(response.content)
            except Exception as error:
                groq_errors.append(f"{model_name}: {error}")
    else:
        groq_errors.append("No Groq API keys are configured")

    try:
        return _invoke_gemini_pool(prompt, custom_api_key, temperature, use_google_search)
    except Exception as google_error:
        raise RuntimeError(
            f"Groq-first LLM call failed after Groq and Gemini key rotation; "
            f"last Groq error: {groq_errors[-1]}; last Gemini error: {google_error}"
        ) from google_error


def _research_prompt(idea: str, industry: str, geographic_market: str) -> str:
    return f"""Research this startup idea using current web evidence.
Idea: {idea}
Industry: {industry}
Target geography: {geographic_market}

Use Google Search grounding. Return only one valid JSON object with exactly these keys:
{{
  "competitors": [{{"name": "string", "market_share": 0.0, "target_audience": "string", "marketing_strategy": "string"}}],
  "opportunity": "string",
  "market_trends": ["string"],
  "market_share_insight": "string",
  "market_sizing": {{"tam": "string", "sam": "string", "som": "string", "confidence": 0, "explanation": "string"}}
}}
Do not add keys or markdown fences. Competitor market shares are numeric percentages.
Ground claims in search results. Estimate TAM, SAM, and SOM consistently and set confidence from 0 to 100.
"""


def _parse_model_json(response_text: str) -> dict:
    """Extract one JSON object from model text, tolerating surrounding code fences or prose."""
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", str(response_text or "").strip(), flags=re.IGNORECASE)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start < 0 or end < start:
        raise ValueError("Model response did not contain a JSON object")
    try:
        payload = json.loads(cleaned[start:end + 1])
    except json.JSONDecodeError as error:
        raise ValueError(f"Model response contained invalid JSON: {error}") from error
    if not isinstance(payload, dict):
        raise ValueError("Model response JSON must be an object")
    return payload


def market_grounding_tool(
    idea: str,
    industry: str,
    geographic_market: str,
    custom_api_key: str | None = None,
) -> ResearchOutput:
    """Gather market research, preferring Groq and using grounded Gemini as failover."""
    prompt = _research_prompt(idea, industry, geographic_market)
    response_text = invoke_llm_groq_first(
        prompt,
        custom_api_key=custom_api_key,
        temperature=0.2,
        use_google_search=True,
    )
    try:
        research = ResearchOutput.model_validate(_parse_model_json(response_text))
    except Exception:
        # A provider response that is not valid against the contract also
        # triggers Gemini failover, even when the initial Groq call returned.
        response_text = _invoke_gemini_pool(prompt, custom_api_key, 0.2, True)
        research = ResearchOutput.model_validate(_parse_model_json(response_text))
    verified_sizing = financial_math_tool(research.market_sizing)
    return research.model_copy(update={"market_sizing": verified_sizing})


def _first_payload_value(item: dict, *keys: str) -> str:
    for key in keys:
        value = item.get(key)
        if value is None:
            continue
        text = str(value).strip()
        if text and text.casefold() not in {"n/a", "na", "none", "null", "unknown"}:
            return text
    return ""


def _failure_bullets(item: dict) -> list[str]:
    bullets: list[str] = []
    for key in ("failure_analysis", "failure_reasons", "cause", "summary", "why_they_failed", "learnings"):
        value = item.get(key)
        if isinstance(value, str) and value.strip().startswith("["):
            try:
                parsed = json.loads(value)
                if isinstance(parsed, list):
                    value = parsed
            except json.JSONDecodeError:
                pass
        values = value if isinstance(value, list) else [value] if value else []
        for entry in values:
            if isinstance(entry, dict):
                entry = entry.get("reason") or entry.get("text") or entry.get("label") or ""
            if not isinstance(entry, str):
                continue
            pieces = re.split(r"(?:\r?\n|(?<=[.!?;])\s+)", entry)
            bullets.extend(
                clean for piece in pieces
                if (clean := re.sub(r"^\s*(?:[-•*]|\d+[.)])\s*", "", piece).strip())
                and clean.casefold() not in {"n/a", "na", "none", "unknown", "no grounded failure details were returned."}
            )
    if bullets:
        return list(dict.fromkeys(bullets))
    return ["No grounded failure details were returned for this startup."]


def _funding_from_text(item: dict) -> str:
    text = " ".join(str(item.get(key) or "") for key in ("cause", "summary", "failure_analysis", "failure_reasons", "learnings"))
    matches = re.findall(
        r"(?:[$₹€£]\s*\d[\d,.]*(?:\s*(?:billion|million|thousand|bn|mn|[bmk]))?|\d[\d,.]*\s*(?:USD|INR|EUR|GBP))",
        text,
        flags=re.IGNORECASE,
    )
    for amount in matches:
        if re.search(r"fund|rais|burn|capital|invest|cash", text, flags=re.IGNORECASE):
            return amount.strip()
    return ""


def _normalize_crag_startup(item: dict) -> dict:
    startup = dict(item)
    funding_text = _funding_from_text(startup)
    startup["cash_burned"] = (
        _first_payload_value(startup, "cash_burned", "funding", "total_funding", "peak_funding", "funding_usd", "how_much_raised_raw")
        or funding_text or "N/A"
    )
    startup["peak_funding"] = (
        _first_payload_value(startup, "peak_funding", "funding", "total_funding", "funding_usd", "how_much_raised_raw")
        or funding_text or "N/A"
    )
    try:
        similarity = float(startup.get("similarity_percentage") or 0)
    except (TypeError, ValueError):
        similarity = 0
    if not similarity:
        score = startup.get("similarity_score", startup.get("score", startup.get("hybrid_score", 0)))
        try:
            similarity = round(float(score) * 100)
        except (TypeError, ValueError):
            similarity = 1
    startup["similarity_percentage"] = max(1, min(99, round(similarity)))
    startup["failure_analysis"] = _failure_bullets(startup)
    return startup


def _contrarian_from_failures(startups: list[dict], candidate: object) -> dict[str, str]:
    reasons = [reason for startup in startups for reason in _failure_bullets(startup)]
    evidence = "; ".join(dict.fromkeys(reasons))
    fallback_risk = (
        f"Retrieved failure records repeatedly cite: {evidence[:500]}"
        if evidence else "The retrieved failure records do not establish a specific strategic risk; validate the highest-cost assumptions before scaling."
    )
    fallback_reality = (
        f"The matched post-mortems document these outcomes: {evidence[:500]}"
        if evidence else "The available historical records are too limited to confirm a contrarian conclusion."
    )
    if isinstance(candidate, dict):
        risk = _first_payload_value(candidate, "strategic_risk", "consensus")
        reality = _first_payload_value(candidate, "empirical_reality", "reality")
    elif isinstance(candidate, str):
        risk, reality = "", candidate.strip()
    else:
        risk, reality = "", ""
    placeholders = ("insufficient evidence", "no contrarian", "data unavailable", "n/a")
    if any(marker in risk.casefold() for marker in placeholders):
        risk = ""
    if any(marker in reality.casefold() for marker in placeholders):
        reality = ""
    return {
        "strategic_risk": risk or fallback_risk,
        "empirical_reality": reality or fallback_reality,
    }


async def crag_postmortem_tool(idea: str, industry: str) -> dict:
    """Retrieve and compact relevant historical startup failures through CRAG."""
    from src.rag.retriever import aget_failed_startups_info

    result = await aget_failed_startups_info(f"{idea} in {industry}")
    startups = [
        _normalize_crag_startup(item)
        for item in (result.get("startups") or [])
        if isinstance(item, dict)
    ]
    risk_graph = result.get("risk_graph") if isinstance(result.get("risk_graph"), dict) else {}
    synthesis = result.get("synthesis") if isinstance(result.get("synthesis"), dict) else {}
    contrarian_candidate = synthesis.get("contrarian_take") or result.get("contrarian_take")
    contrarian_take = _contrarian_from_failures(startups, contrarian_candidate)
    # Preserve the complete CRAG response for the dashboard while keeping the
    # compact alias consumed by the Bear agent.
    cases = startups[:3]
    return {
        **result,
        "startups": startups,
        "summary": result.get("summary", ""),
        "contrarian_take": contrarian_take,
        "risk_graph": risk_graph,
        "top_failure_cases": cases,
        "risk_clusters": risk_graph.get("clusters", {}),
        "confidence_tier": result.get("confidence_level", "Low"),
    }


_MONEY_PATTERN = re.compile(
    r"(?P<currency>[$₹€£])?\s*(?P<amount>\d[\d,]*(?:\.\d+)?)\s*"
    r"(?P<scale>trillion|billion|million|thousand|t|b|m|k)?\b",
    re.IGNORECASE,
)
_SCALE = {
    "": 1.0,
    "k": 1_000.0,
    "thousand": 1_000.0,
    "m": 1_000_000.0,
    "million": 1_000_000.0,
    "b": 1_000_000_000.0,
    "billion": 1_000_000_000.0,
    "t": 1_000_000_000_000.0,
    "trillion": 1_000_000_000_000.0,
}


def _parse_market_amount(value: str) -> float | None:
    match = _MONEY_PATTERN.search(value)
    if match is None:
        return None
    scale = (match.group("scale") or "").casefold()
    return float(match.group("amount").replace(",", "")) * _SCALE[scale]


def financial_math_tool(sizing: MarketSizing) -> MarketSizing:
    """Clamp sizing confidence and reject parseable TAM/SAM/SOM estimates that violate their order."""
    parsed = {
        "TAM": _parse_market_amount(sizing.tam),
        "SAM": _parse_market_amount(sizing.sam),
        "SOM": _parse_market_amount(sizing.som),
    }
    if all(value is not None for value in parsed.values()):
        tam, sam, som = parsed["TAM"], parsed["SAM"], parsed["SOM"]
        if not (som <= sam <= tam):
            raise ValueError(
                f"Market sizing must satisfy SOM <= SAM <= TAM; parsed values were {parsed}"
            )
    return sizing.model_copy(update={"confidence": max(0, min(100, sizing.confidence))})

