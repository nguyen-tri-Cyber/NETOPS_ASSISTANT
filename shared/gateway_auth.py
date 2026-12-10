"""Authenticate service-to-service requests to the LLM gateway."""

import os
from secrets import compare_digest

from fastapi import Header, HTTPException


def gateway_headers() -> dict[str, str]:
    token = os.getenv("NETOPS_INTERNAL_TOKEN", "")
    return {"Authorization": f"Bearer {token}"} if token else {}


def require_gateway_auth(authorization: str | None = Header(default=None)) -> None:
    expected = gateway_headers().get("Authorization")
    if not expected:
        raise HTTPException(503, "Internal AI services are not configured")
    if not compare_digest((authorization or "").encode(), expected.encode()):
        raise HTTPException(401, "Unauthorized", headers={"WWW-Authenticate": "Bearer"})
