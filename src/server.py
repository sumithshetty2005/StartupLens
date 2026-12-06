"""Async FastAPI service for StartupLens analysis and Corrective RAG."""

# Tracing must initialize before modules that import LangChain/Groq.
from src import observability as _observability  # noqa: F401

import asyncio
import json
import hashlib
import logging
import os
import re
from contextlib import asynccontextmanager
from typing import Any

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

from src.cache import AsyncCacheManager
from src.auth import enforce_rate_limit
from src.rag.config import settings

load_dotenv(override=False)
logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
logger = logging.getLogger(__name__)

cache_manager = AsyncCacheManager()
_INFLIGHT_ANALYSES: dict[str, asyncio.Future] = {}
_INFLIGHT_ANALYSES_LOCK = asyncio.Lock()


def _warm_sync_components() -> None:
    from src.rag.analytics_tool import _build_database
    from src.rag.embeddings import _get_dense_model, _get_sparse_model
    from src.rag.ingestion import _build_qdrant_client, _ensure_collection
    from src.rag import retriever
    from src.rag.reranker import CrossEncoderReranker

    client = _build_qdrant_client()
    try:
        # Provision an empty collection on a fresh Compose volume; ingestion can
        # subsequently incrementally populate it without a destructive reset.
        _ensure_collection(client)
        info = client.get_collection(settings.COLLECTION_NAME)
        logger.info("Qdrant warmed", extra={"collection_name": settings.COLLECTION_NAME})
    finally:
        client.close()
    _get_dense_model()
    _get_sparse_model()
    if retriever._RERANKER is None:
        retriever._RERANKER = CrossEncoderReranker()
    _build_database()


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.startup_ready = False
    await cache_manager.connect()
    try:
        await asyncio.to_thread(_warm_sync_components)
        app.state.startup_ready = True
        logger.info("StartupLens startup warmup complete")
    except Exception:
        # Failed warm-up should be visible, but keep health/API available for deployments
        # where the vector collection or model cache is provisioned after process start.
        logger.exception("Startup warmup incomplete")
    yield
    await cache_manager.close()


app = FastAPI(title="StartupLens API", version="2.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class FailedStartupsRequest(BaseModel):
    query: str | None = None
    bypass_cache: bool = False
    custom_api_key: str | None = None


class AnalyzeRequest(BaseModel):
    idea: str = Field(..., min_length=3, max_length=2000)
    industry: str = Field(..., min_length=2, max_length=200)
    geographic_market: str = Field("Global", max_length=100)
    custom_api_key: str | None = None
    extra_context: str = Field("", max_length=3000)
    bypass_cache: bool = False


def _contains_error_placeholder(value: Any) -> bool:
    if isinstance(value, dict):
        return any(_contains_error_placeholder(item) for item in value.values())
    if isinstance(value, list):
        return any(_contains_error_placeholder(item) for item in value)
    if isinstance(value, str):
        lowered = value.lower()
        return any(marker in lowered for marker in (
            "data processing error:", "error running synthesis", "data unavailable due to synthesis error",
            "analysis generated invalid format.", "error parsing results.", "error retrieving consensus view.",
        ))
    return False


def _analysis_cache_input(request: AnalyzeRequest) -> str:
    return f"{request.idea}|{request.industry}|{request.geographic_market}|{request.extra_context}"


def _valid_analysis_result(result: Any) -> bool:
    return (
        isinstance(result, dict)
        and isinstance(result.get("research"), dict)
        and bool(result["research"])
        and isinstance(result.get("strategy"), dict)
        and bool(result["strategy"])
        and not _contains_error_placeholder(result)
    )


def _inflight_key(cache_input: str, custom_api_key: str | None) -> str:
    if not custom_api_key:
        return cache_input
    key_digest = hashlib.sha256(custom_api_key.encode("utf-8")).hexdigest()
    return f"{cache_input}|custom-key:{key_digest}"


async def _coalesced_analysis(request: AnalyzeRequest, cache_input: str) -> dict:
    from src.agents.agent import arun_validation_pipeline

    inflight_key = _inflight_key(cache_input, request.custom_api_key)
    async with _INFLIGHT_ANALYSES_LOCK:
        future = _INFLIGHT_ANALYSES.get(inflight_key)
        if future is None:
            future = asyncio.get_running_loop().create_future()
            _INFLIGHT_ANALYSES[inflight_key] = future
            is_owner = True
        else:
            is_owner = False

    if not is_owner:
        return await asyncio.shield(future)

    try:
        result = await arun_validation_pipeline(
            idea=request.idea,
            industry=request.industry,
            geographic_market=request.geographic_market,
            extra_context=request.extra_context,
            custom_api_key=request.custom_api_key,
        )
        if not _valid_analysis_result(result):
            raise HTTPException(status_code=502, detail={"error": "Analysis pipeline returned an incomplete or invalid result"})
        await cache_manager.set_json(cache_input, result, namespace="analyze")
        future.set_result(result)
        return result
    except BaseException as error:
        if not future.done():
            if isinstance(error, asyncio.CancelledError):
                future.cancel()
            else:
                future.set_exception(error)
                future.add_done_callback(lambda completed: completed.exception() if not completed.cancelled() else None)
        raise
    finally:
        async with _INFLIGHT_ANALYSES_LOCK:
            if _INFLIGHT_ANALYSES.get(inflight_key) is future:
                del _INFLIGHT_ANALYSES[inflight_key]


@app.get("/")
async def root() -> dict:
    return {"status": "StartupLens FastAPI is running"}


@app.post("/analyze", dependencies=[Depends(enforce_rate_limit)])
async def analyze(request: AnalyzeRequest):
    cache_input = _analysis_cache_input(request)
    try:
        if not request.bypass_cache and not request.custom_api_key:
            cached = await cache_manager.get_json(cache_input, namespace="analyze")
            if _valid_analysis_result(cached):
                return cached
        return await _coalesced_analysis(request, cache_input)
    except HTTPException as error:
        detail = error.detail
        body = detail if isinstance(detail, dict) else {"error": str(detail)}
        return JSONResponse(status_code=error.status_code, content=body)


_VALIDATION_NODE_NAMES = {
    "orchestrator_node",
    "market_sizing_agent",
    "crag_postmortem_agent",
    "bull_agent",
    "bear_agent",
    "venture_judge_agent",
}


def _sse_frame(event_name: str, payload: dict) -> str:
    return f"event: {event_name}\ndata: {json.dumps(payload, ensure_ascii=False, default=str)}\n\n"


def _validation_input(request: AnalyzeRequest) -> dict:
    return {
        "idea": request.idea,
        "industry": request.industry,
        "geographic_market": request.geographic_market,
        "extra_context": request.extra_context,
        "custom_api_key": request.custom_api_key,
        "debate_round": 0,
        "max_debate_rounds": 1,
        "agent_trace": [],
        "bull_case": [],
        "bear_case": [],
        "gtm_channels": [],
        "monetization_tiers": [],
    }


@app.post("/api/analyze/stream", dependencies=[Depends(enforce_rate_limit)])
async def analyze_stream(request: AnalyzeRequest):
    from src.agents.agent import build_validation_graph

    async def event_stream():
        final_payload = None
        try:
            graph = build_validation_graph()
            async for event in graph.astream_events(_validation_input(request), version="v2"):
                node_name = event.get("metadata", {}).get("langgraph_node") or event.get("name")
                event_type = event.get("event")
                if node_name not in _VALIDATION_NODE_NAMES or event_type not in {"on_chain_start", "on_chain_end"}:
                    continue

                status = "started" if event_type == "on_chain_start" else "finished"
                yield _sse_frame("agent_step", {"node": node_name, "status": status})

                if node_name == "venture_judge_agent" and status == "finished":
                    output = event.get("data", {}).get("output", {})
                    if isinstance(output, dict):
                        final_payload = output.get("final_payload")

            if _valid_analysis_result(final_payload):
                yield _sse_frame("final_result", final_payload)
            else:
                yield _sse_frame("error", {"error": "Analysis pipeline completed without a valid final payload"})
        except Exception as error:
            # Provider errors may include request details; never log exception text or tracebacks here.
            logger.error("Streaming analysis pipeline failed (%s)", type(error).__name__)
            yield _sse_frame(
                "error",
                {"error": "Analysis pipeline failed", "type": type(error).__name__},
            )

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/api/failed-startups", dependencies=[Depends(enforce_rate_limit)])
async def failed_startups(request: FailedStartupsRequest) -> dict:
    query = (request.query or "").strip()
    if not query:
        return JSONResponse(status_code=400, content={"error": "No 'query' provided in payload"})
    if not request.bypass_cache:
        cached = await cache_manager.get_json(query)
        if cached is not None and not _contains_error_placeholder(cached):
            return cached

    from src.rag.groq import get_groq_api_keys
    from src.rag.retriever import aget_failed_startups_info

    keys = get_groq_api_keys(request.custom_api_key)
    if not keys:
        return JSONResponse(status_code=401, content={"error": "Missing GROQ_API_KEY. Please provide it in .env or as custom_api_key."})
    result = await aget_failed_startups_info(query, groq_api_key=keys[0])
    if result.get("_groq_retryable_error"):
        return JSONResponse(status_code=502, content={"error": "Groq API keys exhausted or invalid", "details": result.pop("_groq_retryable_error")})
    if not _contains_error_placeholder(result):
        await cache_manager.set_json(query, result)
    return result


@app.get("/health")
async def health() -> dict:
    qdrant_status: dict[str, Any]
    try:
        from src.rag.ingestion import _build_qdrant_client

        client = _build_qdrant_client()
        try:
            info = client.get_collection(settings.COLLECTION_NAME)
            qdrant_status = {"connected": True, "collection_name": settings.COLLECTION_NAME,
                             "vectors_count": getattr(info, "vectors_count", None) or info.points_count}
        finally:
            client.close()
    except Exception as error:
        qdrant_status = {"connected": False, "collection_name": settings.COLLECTION_NAME,
                         "vectors_count": None, "error": str(error)}
    redis_connected = await cache_manager.ping()
    return {
        "status": "ok" if qdrant_status["connected"] and redis_connected else "degraded",
        "qdrant": qdrant_status,
        "redis": {"connected": redis_connected, "backend": cache_manager.backend_name},
        "phoenix": {"enabled": bool(settings.ENABLE_PHOENIX_TRACING and _observability._PHOENIX_REGISTERED)},
    }
