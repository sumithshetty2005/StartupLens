"""Optional Supabase JWT authentication and tiered API rate limiting."""

from __future__ import annotations

import hashlib
import os
import time
from functools import lru_cache
from uuid import uuid4

import jwt
from fastapi import Depends, Header, HTTPException, Request
from jwt import PyJWKClient
from redis.exceptions import WatchError


@lru_cache(maxsize=1)
def _jwks_client() -> PyJWKClient:
    jwks_url = os.getenv("SUPABASE_JWKS_URL", "").strip()
    if not jwks_url:
        project_url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
        if not project_url:
            raise RuntimeError("SUPABASE_JWKS_URL or SUPABASE_URL must be configured for JWT verification")
        jwks_url = f"{project_url}/auth/v1/.well-known/jwks.json"
    return PyJWKClient(jwks_url, cache_jwk_set=True, lifespan=300, timeout=5)


def _verify_token(token: str) -> dict:
    header = jwt.get_unverified_header(token)
    algorithm = header.get("alg")
    secret = os.getenv("SUPABASE_JWT_SECRET", "").strip()

    if algorithm == "HS256" and secret:
        key = secret
        algorithms = ["HS256"]
    else:
        signing_key = _jwks_client().get_signing_key_from_jwt(token)
        key = signing_key.key
        algorithms = [algorithm] if algorithm in {"RS256", "ES256", "ES384"} else []
    if not algorithms:
        raise jwt.InvalidAlgorithmError("Unsupported JWT signing algorithm")

    return jwt.decode(
        token,
        key,
        algorithms=algorithms,
        audience="authenticated",
        options={"require": ["exp", "sub", "aud"]},
    )


def get_optional_user(authorization: str | None = Header(default=None)) -> dict:
    """Return guest context when absent; reject any invalid supplied bearer token."""
    if authorization is None:
        return {"tier": "guest", "user_id": None}
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise HTTPException(status_code=401, detail="Invalid or expired session token")
    try:
        claims = _verify_token(token.strip())
        user_id = claims.get("sub")
        if not isinstance(user_id, str) or not user_id:
            raise jwt.InvalidTokenError("Missing subject")
        return {"tier": "authenticated", "user_id": user_id}
    except Exception:
        # Keep token material and verifier internals out of API responses/logs.
        raise HTTPException(status_code=401, detail="Invalid or expired session token") from None


async def enforce_rate_limit(
    request: Request,
    auth_context: dict = Depends(get_optional_user),
) -> None:
    """Apply an atomic Redis sliding window of 10 guest or 50 user requests/hour."""
    from src.server import cache_manager

    tier = "authenticated" if auth_context.get("tier") == "authenticated" else "guest"
    if tier == "authenticated":
        identity = str(auth_context.get("user_id") or "")
        if not identity:
            raise HTTPException(status_code=401, detail="Invalid or expired session token")
        limit = 50
    else:
        forwarded_for = request.headers.get("x-forwarded-for", "")
        identity = forwarded_for.split(",", 1)[0].strip() or (request.client.host if request.client else "unknown")
        limit = 10

    now = time.time()
    window = 3600
    redis_key = "startuplens:rate:" + tier + ":" + hashlib.sha256(identity.encode("utf-8")).hexdigest()
    await cache_manager.connect()
    client = cache_manager.client
    member = f"{now:.6f}:{uuid4().hex}"

    for _ in range(5):
        async with client.pipeline() as pipeline:
            try:
                await pipeline.watch(redis_key)
                entries = await pipeline.zrange(redis_key, 0, -1, withscores=True)
                active_entries = [(item, score) for item, score in entries if score > now - window]
                if len(active_entries) >= limit:
                    retry_after = max(1, int(active_entries[0][1] + window - now + 0.999))
                    await pipeline.unwatch()
                    raise HTTPException(
                        status_code=429,
                        detail="Rate limit exceeded. Please try again later.",
                        headers={"Retry-After": str(retry_after)},
                    )
                pipeline.multi()
                pipeline.zremrangebyscore(redis_key, "-inf", now - window)
                pipeline.zadd(redis_key, {member: now})
                pipeline.expire(redis_key, window)
                await pipeline.execute()
                return
            except WatchError:
                continue

    raise HTTPException(
        status_code=429,
        detail="Rate limit exceeded. Please try again later.",
        headers={"Retry-After": "1"},
    )
