"""Tools used by the StartupLens market-validation agent graph."""

from __future__ import annotations

import json
import os
import re

from google import genai
from google.genai import types
from langchain_groq import ChatGroq

from src.agents.schemas import FailedStartupItem, MarketSizing, ResearchOutput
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


def _derive_primary_trap(startup: dict, allow_explicit: bool = True) -> str:
    explicit = str(startup.get("primary_trap") or "").strip()
    source = str(startup.get("source") or startup.get("source_file") or "")
    is_tabular = "tabular dataset" in source.casefold() or bool(re.search(r"\.csv\b", source, re.IGNORECASE))
    if explicit and not is_tabular and allow_explicit:
        return explicit[:80]

    failures = startup.get("failure_analysis") or _failure_bullets(startup)
    top_failure = failures[0] if isinstance(failures, list) and failures else str(failures)
    signal = f"{startup.get('learnings', '')} {top_failure}".casefold()
    if any(term in signal for term in ("winner take all", "winners take all", "network effect", "dominant leader", "lost to", "market leader")):
        return "Winners Take All"
    if any(term in signal for term in ("platform dependency", "platform dependence", "platform policy", "platform changes", "single platform")):
        return "Platform Dependency"
    if any(term in signal for term in ("premature scaling", "scaled too quickly", "expanded too quickly", "overexpansion", "grew too fast", "rapid expansion")):
        return "Premature Scaling"
    if any(term in signal for term in ("unit economics", "cash burn", "high operational cost", "operational cost", "acquisition cost", "unsustainable cost", "poor margins", "unprofitable", "monetization")):
        return "Unit Economics Breakdown"
    if any(term in signal for term in ("poor market fit", "product-market fit", "market fit", "low adoption", "low demand", "no demand", "weak adoption", "users did not")):
        return "Weak Product-Market Fit"
    if any(term in signal for term in ("competition", "competitive", "incumbent", "competitor", "crowded market", "giants")):
        return "Competitive Entrenchment"
    if any(term in signal for term in ("acquisition stagnation", "customer acquisition", "distribution channel", "could not acquire users")):
        return "Acquisition and Distribution Gap"
    if any(term in signal for term in ("trust", "fraud", "safety", "quality control", "regulatory", "compliance")):
        return "Trust and Execution Risk"
    return "Unvalidated Market Assumptions"


def _synthesize_mitigation_steps(idea: str, industry: str, primary_trap: str) -> list[str]:
    concept = " ".join((idea or "the startup concept").split())
    if len(concept) > 90:
        concept = concept[:87].rsplit(" ", 1)[0] + "…"
    market = (industry or "target").strip()
    focus = f"{concept} in {market}" if market else concept

    playbooks = {
        "Winners Take All": [
            f"Concentrate {focus} in one customer segment or geography until customers and partners create a clear local advantage.",
            "Track repeat use, retention, and partner density by cohort; expand only after agreed go/no-go thresholds are met.",
            "Build a defensible wedge through owned relationships, differentiated supply, or proprietary workflow data before broad expansion.",
        ],
        "Premature Scaling": [
            f"Run {focus} as a focused pilot; hold new regions, features, and permanent hires until the core use case repeats reliably.",
            "Release marketing and hiring spend in stages tied to activation, retention, and customer-acquisition payback targets.",
            "Review churn and failed onboarding weekly, fix the largest activation barrier, and recheck unit economics before each expansion.",
        ],
        "Unit Economics Breakdown": [
            f"Model per-customer contribution margin for {focus}, including fulfillment, support, incentives, and refunds before setting price.",
            "Set a maximum acquisition cost and payback window; pause channels that miss the pre-agreed cohort targets.",
            "Validate willingness to pay with a small paid pilot before committing to inventory, subsidies, or fixed operating costs.",
        ],
        "Weak Product-Market Fit": [
            f"Test the core job for {focus} with target customers through interviews and a small paid or concierge pilot before broad build-out.",
            "Measure activation, repeat use, and retention by cohort; interview users who stop and fix the clearest value or onboarding gap.",
            "Freeze nonessential features and expansion until customers repeatedly use the core offer and show willingness to pay.",
        ],
        "Competitive Entrenchment": [
            f"Narrow {focus} to an underserved segment with a specific unmet job, rather than matching incumbents feature for feature.",
            "Run a side-by-side pilot against the leading alternative and require a measurable customer outcome before scaling spend.",
            "Secure a focused distribution channel or partnership and prove retention there before entering a broad head-to-head market.",
        ],
        "Platform Dependency": [
            f"Keep direct customer relationships and consented customer data for {focus}; do not let one platform own the full funnel.",
            "Build a second acquisition and distribution path, and document a manual fallback for platform policy or API changes.",
            "Track leads and revenue concentration by platform, then set a cap and diversify before the largest source becomes critical.",
        ],
        "Acquisition and Distribution Gap": [
            f"Test two repeatable acquisition channels for {focus} with a narrow {industry or 'target customer'} segment before adding reach.",
            "Measure qualified activation and retention by channel, not clicks; pause sources that fail the pre-set payback target.",
            "Build one owned distribution loop through referrals, partners, or direct customer relationships before increasing paid spend.",
        ],
        "Trust and Execution Risk": [
            f"Pilot {focus} with explicit service, safety, and quality standards that customers can verify before rollout.",
            "Assign an owner and weekly review to each critical operational or compliance control; log exceptions and close them promptly.",
            "Expand only after the pilot meets agreed customer trust, service reliability, and compliance targets across multiple cohorts.",
        ],
    }
    return playbooks.get(primary_trap, [
        f"Test the riskiest assumption behind {focus} with customer interviews and a small paid pilot before committing major spend.",
        "Translate the failure lesson into one measurable weekly guardrail for retention, cash, or service quality and assign an owner.",
        "Set written go/no-go thresholds in advance; pause expansion when the evidence misses them and revise the offer with customers.",
    ])


def _survival_playbook(startup: dict, idea: str, industry: str) -> dict:
    source = str(startup.get("source") or startup.get("source_file") or "")
    is_tabular = "tabular dataset" in source.casefold() or bool(re.search(r"\.csv\b", source, re.IGNORECASE))
    generated_steps = startup.get("mitigation_steps")
    if isinstance(generated_steps, str):
        generated_steps = [generated_steps]
    if not isinstance(generated_steps, list):
        generated_steps = []
    generated_steps = list(dict.fromkeys(step.strip() for step in (generated_steps or []) if isinstance(step, str) and step.strip()))
    primary_trap = _derive_primary_trap(startup, allow_explicit=not is_tabular and len(generated_steps) >= 3)

    if is_tabular:
        steps = _synthesize_mitigation_steps(idea, industry, primary_trap)
    else:
        steps = list(dict.fromkeys(generated_steps))[:3]
        for step in _synthesize_mitigation_steps(idea, industry, primary_trap):
            if len(steps) >= 3:
                break
            if step not in steps:
                steps.append(step)

    validated = FailedStartupItem.model_validate({
        "primary_trap": primary_trap,
        "mitigation_steps": steps,
    })
    return validated.model_dump()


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
    for startup in startups:
        startup.update(_survival_playbook(startup, idea, industry))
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

