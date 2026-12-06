"""Strict contracts for the StartupLens agent validation workflow."""

from __future__ import annotations

from operator import add
from typing import Annotated, TypedDict

from pydantic import BaseModel, ConfigDict, Field, computed_field


class StrictModel(BaseModel):
    """Base for agent-facing models; reject undeclared model output fields."""

    model_config = ConfigDict(extra="forbid", strict=True)


class CompetitorItem(StrictModel):
    name: str
    market_share: float
    target_audience: str
    marketing_strategy: str


class MarketSizing(StrictModel):
    tam: str
    sam: str
    som: str
    confidence: int
    explanation: str


class ResearchOutput(StrictModel):
    competitors: list[CompetitorItem]
    opportunity: str
    market_trends: list[str]
    market_share_insight: str
    market_sizing: MarketSizing


class FailedStartupItem(StrictModel):
    """Required survival-playbook fields for each historical failure card."""

    primary_trap: str = Field(min_length=1)
    mitigation_steps: list[Annotated[str, Field(min_length=1)]] = Field(min_length=3, max_length=3)


class ViabilitySubScores(StrictModel):
    """Founder-favorable scores from 0 to 100 for each dimension."""

    market_headroom: int = Field(ge=0, le=100, description="Weight: 0.20; higher means lower competitive density.")
    defensibility: int = Field(ge=0, le=100, description="Weight: 0.15; higher means stronger moat or entry barriers.")
    capital_efficiency: int = Field(ge=0, le=100, description="Weight: 0.15; higher means lower capital intensity.")
    timing_trends: int = Field(ge=0, le=100, description="Weight: 0.20; higher means more favorable timing and trends.")
    execution_feasibility: int = Field(ge=0, le=100, description="Weight: 0.15; higher means lower operational complexity.")
    scalability: int = Field(ge=0, le=100, description="Weight: 0.15; higher means greater scalability.")


class InvestmentDebate(StrictModel):
    bull_points: list[str]
    bear_points: list[str]
    verdict: str
    confidence: int = Field(ge=0, le=100)
    rationale: str


class Financials(StrictModel):
    revenue_per_user: str
    min_investment: str
    break_even: str = Field(description="Keep the primary value short, such as '24 months'; put qualifications after it in parentheses for the dashboard sub-caption.")
    user_growth_rate: str = Field(description="Keep the primary value short, such as '8% MoM'; put time period or qualifications after it in parentheses for the dashboard sub-caption.")


class Demographics(StrictModel):
    age_groups: dict[str, str | int | float]
    demographics_insight: str


class SWOT(StrictModel):
    strengths: list[str]
    weaknesses: list[str]
    opportunities: list[str]
    threats: list[str]


class StrategyOutput(StrictModel):
    sub_scores: ViabilitySubScores
    postmortem_penalty: int = Field(default=0, ge=0, le=10)
    risk_analysis: str
    roadmap: list[str]
    summary: str
    business_models: list[str]
    user_acquisition: list[str]
    target_users: list[str]
    financials: Financials
    demographics: Demographics
    swot: SWOT
    investment_debate: InvestmentDebate

    @computed_field
    @property
    def viability_score(self) -> int:
        scores = self.sub_scores
        weighted_score = (
            0.20 * scores.market_headroom
            + 0.15 * scores.defensibility
            + 0.15 * scores.capital_efficiency
            + 0.20 * scores.timing_trends
            + 0.15 * scores.execution_feasibility
            + 0.15 * scores.scalability
        )
        return max(0, min(100, round(weighted_score - self.postmortem_penalty)))


class ValidationState(TypedDict, total=False):
    """LangGraph state shared by the validation pipeline nodes."""

    idea: str
    industry: str
    geographic_market: str
    extra_context: str
    custom_api_key: str | None
    market_research: ResearchOutput | dict
    historical_failures: dict
    bull_case: Annotated[list[str], add]
    bear_case: Annotated[list[str], add]
    gtm_channels: Annotated[list[str], add]
    monetization_tiers: Annotated[list[str], add]
    debate_round: int
    max_debate_rounds: int
    final_payload: dict
    agent_trace: Annotated[list[dict], add]

