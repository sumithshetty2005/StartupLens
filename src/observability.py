"""Optional Phoenix/OpenTelemetry tracing and RAG span helpers."""

from __future__ import annotations

import json
import logging
import os
import socket
from contextlib import contextmanager
from functools import wraps
from typing import Any, Callable, Iterator
from urllib.parse import urlsplit

from src.rag.config import settings

logger = logging.getLogger(__name__)

try:
    from opentelemetry import trace
except Exception:  # OpenTelemetry is optional during local development.
    trace = None


_PHOENIX_REGISTERED = False
if settings.ENABLE_PHOENIX_TRACING:
    # The LangGraph input state contains a caller-supplied provider key. Hide
    # instrumented inputs and ensure any captured HTTP auth header is redacted.
    os.environ["OPENINFERENCE_HIDE_INPUTS"] = "true"
    existing_sanitize_fields = os.getenv("OTEL_INSTRUMENTATION_HTTP_CAPTURE_HEADERS_SANITIZE_FIELDS", "")
    sanitize_fields = {field.strip().casefold() for field in existing_sanitize_fields.split(",") if field.strip()}
    sanitize_fields.update({"authorization", "proxy-authorization"})
    os.environ["OTEL_INSTRUMENTATION_HTTP_CAPTURE_HEADERS_SANITIZE_FIELDS"] = ",".join(sorted(sanitize_fields))
    try:
        endpoint = urlsplit(settings.PHOENIX_ENDPOINT)
        host = endpoint.hostname or "localhost"
        port = endpoint.port or (443 if endpoint.scheme == "https" else 6006)
        with socket.create_connection((host, port), timeout=0.25):
            pass
    except (OSError, ValueError):
        logger.info(
            "Arize Phoenix collector unreachable at %s; OpenTelemetry export disabled",
            settings.PHOENIX_ENDPOINT,
        )
    else:
        try:
            from phoenix.otel import register

            register(
                project_name="startuplens-prod",
                endpoint=settings.PHOENIX_ENDPOINT,
                auto_instrument=True,
            )
            _PHOENIX_REGISTERED = True
            logger.info("Phoenix tracing enabled for project startuplens-prod")
        except Exception as error:
            logger.warning("Phoenix tracing unavailable; continuing without collector: %s", error)


_tracer = trace.get_tracer("startuplens.rag") if trace is not None else None


def _as_mapping(value: Any) -> dict:
    if isinstance(value, dict):
        return value
    if hasattr(value, "model_dump"):
        try:
            return value.model_dump()
        except Exception:
            return {}
    return {}


def _span_attributes(state: Any = None, update: Any = None) -> dict[str, Any]:
    state_map = _as_mapping(state)
    update_map = _as_mapping(update)
    query_intel = _as_mapping(update_map.get("query_intel") or state_map.get("query_intel"))
    attributes: dict[str, Any] = {}

    route = query_intel.get("route")
    if route is not None:
        attributes["retrieval.route"] = str(route)
    filters = query_intel.get("extracted_filters")
    if filters is not None:
        attributes["retrieval.applied_filters"] = json.dumps(filters, sort_keys=True, default=str)

    candidates = update_map.get("candidates", state_map.get("candidates"))
    if candidates is not None:
        attributes["retrieval.candidate_count"] = len(candidates)
    confidence = update_map.get("confidence_score", state_map.get("confidence_score"))
    if confidence is not None:
        try:
            attributes["retrieval.confidence_score"] = float(confidence)
        except (TypeError, ValueError):
            pass
    tier = update_map.get("confidence_tier", state_map.get("confidence_tier"))
    if tier is not None:
        attributes["retrieval.confidence_tier"] = str(tier)
    return attributes


def set_rag_span_attributes(state: Any = None, update: Any = None, **attributes: Any) -> None:
    """Attach current RAG state and explicitly supplied values to the active span."""
    if trace is None:
        return
    span = trace.get_current_span()
    if not span or not span.is_recording():
        return
    for key, value in {**_span_attributes(state, update), **attributes}.items():
        if any(secret_name in str(key).casefold() for secret_name in ("custom_api_key", "authorization", "access_token", "refresh_token")):
            continue
        if value is None:
            continue
        if isinstance(value, (dict, list, tuple, set)):
            value = json.dumps(value, sort_keys=True, default=str)
        try:
            span.set_attribute(key, value)
        except Exception:
            logger.debug("Skipped unsupported span attribute %s", key, exc_info=True)


@contextmanager
def rag_trace_context(span_name: str, span_kind: str = "CHAIN", **attributes: Any) -> Iterator[Any]:
    """Context helper for tracing non-node RAG work with OpenInference attributes."""
    if _tracer is None or not settings.ENABLE_PHOENIX_TRACING:
        yield None
        return
    with _tracer.start_as_current_span(span_name) as span:
        span.set_attribute("openinference.span.kind", span_kind)
        set_rag_span_attributes(**attributes)
        yield span


def trace_rag_step(span_name: str, span_kind: str = "CHAIN") -> Callable:
    """Decorate sync/async LangGraph nodes with a span and RAG state attributes."""
    def decorate(function: Callable) -> Callable:
        if getattr(function, "_rag_traced", False):
            return function

        if asyncio_is_coroutine(function):
            @wraps(function)
            async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
                if _tracer is None or not settings.ENABLE_PHOENIX_TRACING:
                    return await function(*args, **kwargs)
                with _tracer.start_as_current_span(span_name) as span:
                    span.set_attribute("openinference.span.kind", span_kind)
                    state = args[0] if args else kwargs.get("state")
                    set_rag_span_attributes(state)
                    try:
                        result = await function(*args, **kwargs)
                        set_rag_span_attributes(state, result)
                        return result
                    except Exception as error:
                        span.record_exception(Exception(f"{type(error).__name__}: details redacted"))
                        raise
            async_wrapper._rag_traced = True
            return async_wrapper

        @wraps(function)
        def sync_wrapper(*args: Any, **kwargs: Any) -> Any:
            if _tracer is None or not settings.ENABLE_PHOENIX_TRACING:
                return function(*args, **kwargs)
            with _tracer.start_as_current_span(span_name) as span:
                span.set_attribute("openinference.span.kind", span_kind)
                state = args[0] if args else kwargs.get("state")
                set_rag_span_attributes(state)
                try:
                    result = function(*args, **kwargs)
                    set_rag_span_attributes(state, result)
                    return result
                except Exception as error:
                    span.record_exception(Exception(f"{type(error).__name__}: details redacted"))
                    raise
        sync_wrapper._rag_traced = True
        return sync_wrapper
    return decorate


def asyncio_is_coroutine(function: Callable) -> bool:
    # Kept as a helper to avoid importing asyncio on application startup.
    import inspect

    return inspect.iscoroutinefunction(function)
