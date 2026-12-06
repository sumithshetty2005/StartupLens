"""Shared Groq invocation with explicit credentials and 401/429 key rotation."""

from __future__ import annotations

import asyncio
import inspect
import logging
import time
from collections.abc import Awaitable, Callable, Iterable
from typing import Any

from src.rag.config import settings

logger = logging.getLogger(__name__)


def get_groq_api_keys(api_key: str | None = None, api_keys: Iterable[str] | None = None) -> list[str]:
    """Return deduplicated credentials, trying a caller-supplied key first."""
    candidates: list[str] = []
    if api_key:
        candidates.extend(api_key.split(","))
    configured_keys = api_keys if api_keys is not None else settings.GROQ_API_KEYS_LIST
    candidates.extend(configured_keys.split(",") if isinstance(configured_keys, str) else configured_keys)
    if not candidates and settings.GROQ_API_KEY:
        candidates.append(settings.GROQ_API_KEY)
    return list(dict.fromkeys(key.strip() for key in candidates if key and key.strip()))


def is_groq_auth_or_rate_limit(error: Exception) -> bool:
    """Recognize the key-specific and quota failures that should rotate keys."""
    response = getattr(error, "response", None)
    status = (
        getattr(error, "status_code", None)
        or getattr(error, "code", None)
        or getattr(response, "status_code", None)
    )
    message = f"{status or ''} {error}".upper()
    return str(status) in {"401", "429"} or any(
        marker in message
        for marker in (
            "401 UNAUTHORIZED",
            "INVALID_API_KEY",
            "INVALID API KEY",
            "429 TOO MANY",
            "RATE LIMIT",
            "RATE_LIMIT",
            "RESOURCE_EXHAUSTED",
            "TPM LIMIT",
        )
    )


def invoke_groq_with_rotation(
    build_llm_fn: Callable[[str], Any],
    prompt_or_messages: Any,
    *,
    api_key: str | None = None,
    api_keys: Iterable[str] | None = None,
) -> Any:
    """Build and invoke with each configured key; rotate on 401 or 429 only."""
    keys = get_groq_api_keys(api_key, api_keys)
    if not keys:
        raise RuntimeError("No Groq API keys configured")

    for pass_index in range(2):
        pass_errors: list[Exception] = []
        for index, current_key in enumerate(keys):
            try:
                llm = build_llm_fn(current_key)
                return llm.invoke(prompt_or_messages)
            except Exception as error:
                if not is_groq_auth_or_rate_limit(error):
                    raise
                pass_errors.append(error)
                if index < len(keys) - 1:
                    logger.warning("Groq request failed with an auth/rate-limit error; rotating to key %s", index + 2)
        if pass_index == 0 and pass_errors and all(_is_groq_429(error) for error in pass_errors):
            logger.warning("All Groq keys are rate limited; retrying the key pool in 8 seconds")
            time.sleep(8.0)
            continue
        raise pass_errors[-1]
    raise RuntimeError("Groq key rotation finished without a response")


async def ainvoke_groq_with_rotation(
    build_llm_fn: Callable[[str], Any],
    prompt_or_messages: Any,
    *,
    api_key: str | None = None,
    api_keys: Iterable[str] | None = None,
    before_attempt: Callable[[], Awaitable[None]] | None = None,
) -> Any:
    """Async counterpart with the same explicit-key rotation behavior."""
    keys = get_groq_api_keys(api_key, api_keys)
    if not keys:
        raise RuntimeError("No Groq API keys configured")

    for pass_index in range(2):
        pass_errors: list[Exception] = []
        for index, current_key in enumerate(keys):
            try:
                if before_attempt is not None:
                    await before_attempt()
                llm = build_llm_fn(current_key)
                response = llm.ainvoke(prompt_or_messages)
                return await response if inspect.isawaitable(response) else response
            except Exception as error:
                if not is_groq_auth_or_rate_limit(error):
                    raise
                pass_errors.append(error)
                if index < len(keys) - 1:
                    logger.warning("Async Groq request failed with an auth/rate-limit error; rotating to key %s", index + 2)
        if pass_index == 0 and pass_errors and all(_is_groq_429(error) for error in pass_errors):
            logger.warning("All Groq keys are rate limited; retrying the key pool in 8 seconds")
            await asyncio.sleep(8.0)
            continue
        raise pass_errors[-1]
    raise RuntimeError("Groq key rotation finished without a response")


def _is_groq_429(error: Exception) -> bool:
    response = getattr(error, "response", None)
    status = getattr(error, "status_code", None) or getattr(error, "code", None) or getattr(response, "status_code", None)
    message = f"{status or ''} {error}".upper()
    return str(status) == "429" or any(marker in message for marker in ("429", "RATE LIMIT", "RATE_LIMIT", "RESOURCE_EXHAUSTED", "TPM LIMIT"))
