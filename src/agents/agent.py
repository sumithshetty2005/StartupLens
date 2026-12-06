import os
import logging
from dotenv import load_dotenv

load_dotenv()
logger = logging.getLogger(__name__)
api_key = os.getenv("GOOGLE_API_KEY")

model_primary_name = "gemini-2.5-flash"
model_fallback_name = "gemini-2.5-flash"
groq_primary_model_name = "openai/gpt-oss-120b"
groq_secondary_model_name = "qwen/qwen3.8-27b"

class NativeAgentWrapper:
    def __init__(self, client, model_name, config, api_key=None):
        self.client = client
        self.model_name = model_name
        self.config = config
        self.api_key = api_key

def create_agent_graph(target_model_name, target_api_key=None):
    key_to_use = target_api_key if target_api_key else os.getenv("GOOGLE_API_KEY")
    # Preserve the legacy wrapper API while deferring provider choice to the
    # shared Groq-first helper. Gemini is initialized only if Groq fails.
    model_name = "gemini-2.5-flash" if "flash" in target_model_name.lower() else target_model_name
    config = {"use_google_search": True}
    return NativeAgentWrapper(None, model_name, config, api_key=key_to_use)

def run_agent(agent_wrapper, prompt_text):
    try:
        from src.agents.tools import invoke_llm_groq_first

        return invoke_llm_groq_first(
            prompt_text,
            custom_api_key=getattr(agent_wrapper, "api_key", None),
            temperature=0.2,
            use_google_search=bool((agent_wrapper.config or {}).get("use_google_search", False)),
        )
    except Exception as e:
        error_str = str(e)
        # Provider exceptions can contain request details or credential material.
        logger.error("Legacy agent call failed after provider fallback (%s)", type(e).__name__)
        if "429" in error_str or "quota" in error_str.lower() or "limit" in error_str.lower() or "exhausted" in error_str.lower():
             raise RuntimeError("API_QUOTA_EXHAUSTED") from e
        raise


def build_validation_graph():
    """Build and return the compiled six-agent market-validation graph."""
    from src.agents.graph import build_validation_graph as _build_validation_graph

    return _build_validation_graph()


async def arun_validation_pipeline(
    idea: str,
    industry: str,
    geographic_market: str = "Global",
    extra_context: str = "",
    custom_api_key: str | None = None,
) -> dict:
    """Run the agentic validation graph and return its dashboard-ready payload."""
    graph = build_validation_graph()
    result = await graph.ainvoke({
        "idea": idea,
        "industry": industry,
        "geographic_market": geographic_market,
        "extra_context": extra_context,
        "custom_api_key": custom_api_key,
        "debate_round": 0,
        "max_debate_rounds": 1,
        "agent_trace": [],
        "bull_case": [],
        "bear_case": [],
        "gtm_channels": [],
        "monetization_tiers": [],
    })
    return result["final_payload"]
