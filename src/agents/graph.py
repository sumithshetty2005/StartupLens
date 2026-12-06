"""Six-node LangGraph for parallel market validation and adversarial review."""

from __future__ import annotations

import re
from typing import Literal

from langgraph.graph import END, START, StateGraph
from pydantic import Field

from src.agents.schemas import (
    InvestmentDebate,
    ResearchOutput,
    StrictModel,
    StrategyOutput,
    ValidationState,
)
from src.agents.tools import (
    _parse_model_json,
    _invoke_gemini_pool,
    crag_postmortem_tool,
    invoke_llm_groq_first,
    market_grounding_tool,
)
from src.observability import trace_rag_step


class _BullResponse(StrictModel):
    points: list[str] = Field(min_length=3, max_length=3)
    gtm_channels: list[str]
    monetization_tiers: list[str]


class _BearPoint(StrictModel):
    point: str
    cited_companies: list[str]
    evidence: str


class _BearResponse(StrictModel):
    points: list[_BearPoint] = Field(min_length=3, max_length=3)


def _trace_entry(agent: str, status: str = "complete", **details: object) -> list[dict]:
    return [{"agent": agent, "status": status, **details}]


def _as_research(value: ResearchOutput | dict) -> ResearchOutput:
    return value if isinstance(value, ResearchOutput) else ResearchOutput.model_validate(value)


def _invoke_agent_json(
    model: type[StrictModel],
    prompt: str,
    custom_api_key: str | None = None,
) -> StrictModel:
    """Run Groq-first provider failover, then validate the returned JSON strictly."""
    schema_prompt = f"{prompt}\nReturn only JSON matching this schema:\n{model.model_json_schema()}"
    response_text = invoke_llm_groq_first(
        schema_prompt,
        custom_api_key=custom_api_key,
        temperature=0.2,
        use_google_search=False,
    )
    try:
        return model.model_validate(_parse_model_json(response_text))
    except Exception:
        # Treat malformed or schema-invalid Groq JSON as a provider failure too.
        gemini_text = _invoke_gemini_pool(
            schema_prompt,
            custom_api_key,
            0.2,
            False,
        )
        return model.model_validate(_parse_model_json(gemini_text))


@trace_rag_step("agents.orchestrator", span_kind="CHAIN")
def orchestrator_node(state: ValidationState) -> dict:
    idea = re.sub(r"\s+", " ", str(state.get("idea", ""))).strip()
    industry = re.sub(r"\s+", " ", str(state.get("industry", ""))).strip()
    geography = re.sub(r"\s+", " ", str(state.get("geographic_market", "Global"))).strip() or "Global"
    extra_context = re.sub(r"\s+", " ", str(state.get("extra_context", ""))).strip()
    if not idea or not industry:
        raise ValueError("Both idea and industry are required for validation")
    deep_review = bool(re.search(r"\b(deep|thorough|comprehensive|in[- ]depth)\b", extra_context, re.IGNORECASE))
    return {
        "idea": idea,
        "industry": industry,
        "geographic_market": geography,
        "extra_context": extra_context,
        "debate_round": 0,
        "max_debate_rounds": 2 if deep_review else 1,
        "agent_trace": _trace_entry("orchestrator", idea=idea, industry=industry, max_debate_rounds=2 if deep_review else 1),
    }


@trace_rag_step("agents.market_sizing", span_kind="CHAIN")
def market_sizing_agent(state: ValidationState) -> dict:
    research = market_grounding_tool(
        state["idea"],
        state["industry"],
        state["geographic_market"],
        state.get("custom_api_key"),
    )
    sizing = research.market_sizing
    return {
        "market_research": research,
        "agent_trace": _trace_entry("market_sizing_agent", confidence=sizing.confidence),
    }


@trace_rag_step("agents.crag_postmortem", span_kind="RETRIEVER")
async def crag_postmortem_agent(state: ValidationState) -> dict:
    failures = await crag_postmortem_tool(state["idea"], state["industry"])
    return {
        "historical_failures": failures,
        "agent_trace": _trace_entry(
            "crag_postmortem_agent",
            case_count=len(failures.get("top_failure_cases", [])),
            confidence_tier=failures.get("confidence_tier", "Low"),
        ),
    }


@trace_rag_step("agents.bull", span_kind="CHAIN")
def bull_agent(state: ValidationState) -> dict:
    research = _as_research(state["market_research"])
    prompt = f"""Act as the Bull investor in round {state.get('debate_round', 0) + 1}.
Write exactly three concise, evidence-led investment thesis points. Also provide practical
go-to-market channels and monetization tiers. Never invent market facts; use only this research.

Idea: {state['idea']}
Industry/geography: {state['industry']} / {state['geographic_market']}
Extra context: {state.get('extra_context', '')}
Round history: {state.get('bull_case', [])} {state.get('bear_case', [])}
Market research: {research.model_dump_json()}
"""
    result = _invoke_agent_json(_BullResponse, prompt, state.get("custom_api_key"))
    return {
        "bull_case": result.points,
        "gtm_channels": result.gtm_channels,
        "monetization_tiers": result.monetization_tiers,
        "agent_trace": _trace_entry("bull_agent", round=state.get("debate_round", 0) + 1),
    }


_GENERIC_CAPITALIZED = {
    "ai", "api", "b2b", "b2c", "cac", "eu", "gdp", "gtm", "llm", "ltv", "pmf", "sam", "som", "tam", "us", "usa", "uk", "url", "usd", "vc"
}


def _ungrounded_name_in_point(point: str, allowed_names: set[str]) -> bool:
    allowed = {name.casefold() for name in allowed_names}
    # Catch likely company-name tokens, including single-token brands, while
    # ignoring the sentence-initial word and standard business acronyms.
    for match in re.finditer(r"\b[A-Z][A-Za-z0-9&.-]{2,}\b", point):
        token = match.group(0)
        if match.start() == 0 or token.casefold() in _GENERIC_CAPITALIZED:
            continue
        if not any(token.casefold() in name for name in allowed):
            return True
    return False


@trace_rag_step("agents.bear", span_kind="CHAIN")
def bear_agent(state: ValidationState) -> dict:
    research = _as_research(state["market_research"])
    failures = state.get("historical_failures", {})
    cases = failures.get("top_failure_cases", [])
    allowed_names = {
        str(case.get("name", "")).strip()
        for case in cases
        if isinstance(case, dict) and str(case.get("name", "")).strip()
    }
    evidence = {
        "cases": cases,
        "risk_clusters": failures.get("risk_clusters", {}),
        "confidence_tier": failures.get("confidence_tier", "Low"),
        "market_research": research.model_dump(),
    }
    prompt = f"""Act as a skeptical Bear investor in round {state.get('debate_round', 0) + 1}.
Return exactly three concise risk points. Each point must cite at least one exact company name
from the retrieved historical post-mortem cases below, and quote or accurately summarize the
associated failure evidence. Do not introduce any other company names or unsupported facts.
If the cases do not support a distinct point, say the evidence is insufficient rather than inventing one.

Idea: {state['idea']} ({state['industry']}, {state['geographic_market']})
Market research: {research.model_dump_json()}
Historical failure evidence (authoritative allowed company names): {evidence}
Bull thesis so far: {state.get('bull_case', [])}
"""
    result = _invoke_agent_json(_BearResponse, prompt, state.get("custom_api_key"))
    safe_points: list[str] = []
    for item in result.points:
        citations = {name.casefold() for name in item.cited_companies}
        if not citations or not citations.issubset({name.casefold() for name in allowed_names}):
            continue
        if _ungrounded_name_in_point(item.point, allowed_names):
            continue
        if not any(name.casefold() in item.evidence.casefold() for name in allowed_names):
            continue
        safe_points.append(f"{item.point} [{', '.join(item.cited_companies)}]")
    safe_points = safe_points[:3]
    for case in cases:
        if len(safe_points) >= 3:
            break
        if not isinstance(case, dict):
            continue
        name = str(case.get("name", "")).strip()
        failure = str(case.get("failure_analysis") or case.get("learnings") or "").strip()
        if name and failure:
            safe_points.append(f"Retrieved post-mortem: {name} reports {failure[:160]}")

    # If CRAG returned too few named cases, ground the remaining cautions in
    # the market research that is already part of this pipeline run.
    research_evidence = [
        f"Market research: {research.market_share_insight}",
        f"Opportunity evidence: {research.opportunity}",
        *[f"Market trend: {trend}" for trend in research.market_trends],
    ]
    for evidence_item in research_evidence:
        if len(safe_points) >= 3:
            break
        if evidence_item.split(": ", 1)[-1].strip():
            safe_points.append(f"Validate the downside implied by {evidence_item[:170]}")
    evidence_gaps = [
        "CRAG and market evidence is insufficient to confirm execution feasibility; validate operations with a pilot.",
        "The available evidence does not establish sustainable unit economics; verify costs and margins before scaling.",
        "The retrieved evidence is too limited to quantify downside risk; validate demand before increasing investment.",
    ]
    while len(safe_points) < 3:
        safe_points.append(evidence_gaps[len(safe_points) % len(evidence_gaps)])
    return {
        "bear_case": safe_points,
        "debate_round": state.get("debate_round", 0) + 1,
        "agent_trace": _trace_entry(
            "bear_agent",
            round=state.get("debate_round", 0) + 1,
            accepted_points=len(safe_points),
        ),
    }


def should_continue_debate(state: ValidationState) -> Literal["bull_agent", "venture_judge_agent"]:
    if state.get("debate_round", 0) < state.get("max_debate_rounds", 1):
        return "bull_agent"
    return "venture_judge_agent"


@trace_rag_step("agents.venture_judge", span_kind="CHAIN")
def venture_judge_agent(state: ValidationState) -> dict:
    research = _as_research(state["market_research"])
    failures = state.get("historical_failures", {})
    prompt = f"""You are the impartial venture judge. Adjudicate the complete Bull/Bear transcript,
market research, and retrieved post-mortems. Do not invent evidence. Scores are founder-favorable
integers from 0 to 100; 100 is favorable on every dimension. Set the postmortem_penalty from 0 to 10.
The Python model computes the final viability_score; do not supply that score.

Idea: {state['idea']}
Industry: {state['industry']}
Geography: {state['geographic_market']}
Context: {state.get('extra_context', '')}
Research: {research.model_dump_json()}
Historical failures: {failures}
Bull points: {state.get('bull_case', [])}
Bear points: {state.get('bear_case', [])}
GTM channels: {state.get('gtm_channels', [])}
Monetization tiers: {state.get('monetization_tiers', [])}

Populate every StrategyOutput field, including SWOT, roadmap, financials, demographics, and an
investment_debate containing the accumulated points, verdict, confidence, and rationale.
"""
    strategy = _invoke_agent_json(StrategyOutput, prompt, state.get("custom_api_key"))
    strategy = strategy.model_copy(update={
        "investment_debate": InvestmentDebate(
            bull_points=list(state.get("bull_case", [])),
            bear_points=list(state.get("bear_case", [])),
            verdict=strategy.investment_debate.verdict,
            confidence=strategy.investment_debate.confidence,
            rationale=strategy.investment_debate.rationale,
        )
    })
    research_payload = research.model_dump(mode="json")
    strategy_payload = strategy.model_dump(mode="json")
    # Keep the dashboard's existing debate field names alongside the richer schema.
    debate = strategy_payload["investment_debate"]
    debate.update({
        "bull_agent": debate["bull_points"],
        "bear_agent": debate["bear_points"],
        "judge_verdict": debate["verdict"],
        "judge_reasoning": debate["rationale"],
        "judge_confidence": debate["confidence"],
    })
    final_payload = {
        "idea": state["idea"],
        "industry": state["industry"],
        "research": research_payload,
        "strategy": strategy_payload,
        "historical_failures": failures,
    }
    return {
        "final_payload": final_payload,
        "agent_trace": _trace_entry("venture_judge_agent", viability_score=strategy.viability_score),
    }


def build_validation_graph():
    """Compile the six-node fan-out, debate-loop, and judge-synthesis graph."""
    graph = StateGraph(ValidationState)
    graph.add_node("orchestrator_node", orchestrator_node)
    graph.add_node("market_sizing_agent", market_sizing_agent)
    graph.add_node("crag_postmortem_agent", crag_postmortem_agent)
    graph.add_node("bull_agent", bull_agent)
    graph.add_node("bear_agent", bear_agent)
    graph.add_node("venture_judge_agent", venture_judge_agent)

    graph.add_edge(START, "orchestrator_node")
    graph.add_edge("orchestrator_node", "market_sizing_agent")
    graph.add_edge("orchestrator_node", "crag_postmortem_agent")
    graph.add_edge(["market_sizing_agent", "crag_postmortem_agent"], "bull_agent")
    graph.add_edge("bull_agent", "bear_agent")
    graph.add_conditional_edges(
        "bear_agent",
        should_continue_debate,
        {"bull_agent": "bull_agent", "venture_judge_agent": "venture_judge_agent"},
    )
    graph.add_edge("venture_judge_agent", END)
    return graph.compile()

