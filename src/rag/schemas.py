"""Typed contracts for normalized RAG records, query routing, and API output."""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class StartupRecord(BaseModel):
    model_config = ConfigDict(extra="ignore")

    point_id: str = ""
    content_hash: str = ""
    name: str = ""
    sector: str = ""
    years_of_operation: str = ""
    start_year: int | None = None
    end_year: int | None = None
    lifespan_years: float | None = None
    what_they_did: str = ""
    how_much_raised_raw: str = ""
    funding_usd: float | None = None
    why_they_failed: str = ""
    takeaway: str = ""
    failure_reasons: list[str] = Field(default_factory=list)
    source_file: str = ""
    is_thin_record: bool = False
    serialized_text: str = ""


class QueryIntelligence(BaseModel):
    cleaned_query: str
    canonical_concept: str = ""
    industry: str = ""
    business_model: str = ""
    sub_queries: list[str] = Field(default_factory=list)
    extracted_filters: dict[str, Any] = Field(default_factory=dict)
    route: str = "hybrid_rag"


class GhostTownStartup(BaseModel):
    model_config = ConfigDict(extra="allow")

    name: str
    sector: str = "N/A"
    years_of_operation: str = "N/A"
    product_type: str = "N/A"
    cash_burned: str = "N/A"
    peak_funding: str = "N/A"
    failure_analysis: str = "N/A"
    learnings: str = "N/A"
    primary_trap: str = ""
    mitigation_steps: list[str] = Field(default_factory=list)
    source: str = ""
    hybrid_score: float = 0.0
    similarity_percentage: int = 50
    matched_features: list[str] = Field(default_factory=list)
    different_features: list[str] = Field(default_factory=list)


class RiskGraph(BaseModel):
    model_config = ConfigDict(extra="allow")

    clusters: dict[str, float] = Field(default_factory=dict)
    summary: str = ""


class ContrarianTake(BaseModel):
    consensus: str = ""
    reality: str = ""


class FailureSynthesis(BaseModel):
    model_config = ConfigDict(extra="allow")

    competitor_summary: str = ""
    historical_failure_patterns: str = ""
    market_saturation_analysis: str = ""
    opportunity_analysis: str = ""
    risk_analysis: str = ""
    recommendation: str = ""
    contrarian_take: ContrarianTake = Field(default_factory=ContrarianTake)


class GhostTownResponse(BaseModel):
    """The existing /api/failed-startups response contract consumed by Dashboard."""

    model_config = ConfigDict(extra="allow")

    startups: list[GhostTownStartup] = Field(default_factory=list)
    summary: str = ""
    is_fallback: bool = False
    confidence_level: str = "Low"
    hybrid_score: float = 0.0
    risk_graph: RiskGraph = Field(default_factory=RiskGraph)
    synthesis: FailureSynthesis = Field(default_factory=FailureSynthesis)
    local_references: list[GhostTownStartup] = Field(default_factory=list)
