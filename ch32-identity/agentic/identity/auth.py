"""Authentication: password hashing and bearer-token validation.

Tokens are HS256 JWTs locally. The claim checks (iss, aud, exp, iat, sub) are the same
ones an OIDC resource server performs; in Azure the verifier is switched to the
Entra ID JWKS endpoint without changing callers. Permissions are re-derived from roles
on every request, so a role change takes effect immediately.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import time
from dataclasses import dataclass
from typing import Any

import jwt

from agentic.core.config import Settings
from agentic.identity.rbac import permissions_for

_PBKDF2_ITERATIONS = 210_000


@dataclass(frozen=True)
class Principal:
    user_id: str
    username: str
    display_name: str
    tenant_id: str
    tenant_slug: str
    roles: tuple[str, ...]
    permissions: frozenset[str]

    def has(self, permission: str) -> bool:
        return permission in self.permissions


def hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt or os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, _PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${_PBKDF2_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, iterations, salt_hex, digest_hex = stored.split("$")
    except ValueError:
        return False
    if scheme != "pbkdf2_sha256":
        return False
    candidate = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt_hex), int(iterations))
    return hmac.compare_digest(candidate.hex(), digest_hex)


def issue_token(settings: Settings, *, user_id: str, tenant_id: str, tenant_slug: str, roles: list[str]) -> tuple[str, int]:
    now = int(time.time())
    claims: dict[str, Any] = {
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
        "sub": user_id,
        "tid": tenant_id,
        "tslug": tenant_slug,
        "roles": roles,
        "iat": now,
        "exp": now + settings.jwt_ttl_seconds,
    }
    token = jwt.encode(claims, settings.jwt_secret.get_secret_value(), algorithm="HS256")
    return token, settings.jwt_ttl_seconds


class TokenError(Exception):
    pass


def verify_token(settings: Settings, token: str) -> Principal:
    try:
        claims = jwt.decode(
            token,
            settings.jwt_secret.get_secret_value(),
            algorithms=["HS256"],
            audience=settings.jwt_audience,
            issuer=settings.jwt_issuer,
            options={"require": ["exp", "iat", "sub", "iss", "aud"]},
        )
    except jwt.PyJWTError as exc:
        raise TokenError(str(exc)) from exc
    roles = tuple(claims.get("roles", []))
    return Principal(
        user_id=claims["sub"],
        username=claims.get("preferred_username", ""),
        display_name="",
        tenant_id=claims["tid"],
        tenant_slug=claims.get("tslug", ""),
        roles=roles,
        permissions=permissions_for(roles),
    )
