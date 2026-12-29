import time
import jwt
import pytest

from agentic.core.config import Settings
from agentic.identity.auth import TokenError, hash_password, issue_token, verify_password, verify_token
from agentic.identity.rbac import allowed_classifications, permissions_for
from agentic.identity.ratelimit import RateLimiter


SETTINGS = Settings(jwt_secret="test-secret-that-is-long-enough-0123456789")


class _Unreachable:
    pass


def test_password_hash_roundtrip_and_rejects_wrong_password():
    stored = hash_password("correct horse")
    assert verify_password("correct horse", stored)
    assert not verify_password("wrong", stored)
    assert not verify_password("x", "not-a-hash")


def test_token_carries_tenant_and_roles_and_derives_permissions():
    token, ttl = issue_token(SETTINGS, user_id="u1", tenant_id="t1", tenant_slug="acme", roles=["business_user"])
    principal = verify_token(SETTINGS, token)
    assert principal.tenant_id == "t1" and ttl == SETTINGS.jwt_ttl_seconds
    assert "approvals:decide" in principal.permissions
    assert "tools:manage" not in principal.permissions


def test_expired_token_is_rejected():
    claims = {"iss": SETTINGS.jwt_issuer, "aud": SETTINGS.jwt_audience, "sub": "u", "tid": "t",
              "roles": [], "iat": int(time.time()) - 100, "exp": int(time.time()) - 10}
    token = jwt.encode(claims, SETTINGS.jwt_secret.get_secret_value(), algorithm="HS256")
    with pytest.raises(TokenError):
        verify_token(SETTINGS, token)


def test_token_with_wrong_audience_is_rejected():
    claims = {"iss": SETTINGS.jwt_issuer, "aud": "other", "sub": "u", "tid": "t", "roles": [],
              "iat": int(time.time()), "exp": int(time.time()) + 60}
    token = jwt.encode(claims, SETTINGS.jwt_secret.get_secret_value(), algorithm="HS256")
    with pytest.raises(TokenError):
        verify_token(SETTINGS, token)


def test_clearance_follows_strongest_role():
    assert allowed_classifications(["business_user"]) == ["public", "internal"]
    assert "restricted" in allowed_classifications(["security_admin"])
    assert allowed_classifications(["unknown_role"]) == ["public"]  # public content is visible to everyone


def test_unknown_role_grants_no_permissions():
    assert permissions_for(["nobody"]) == frozenset()


def test_rate_limiter_blocks_after_limit_in_process():
    limiter = RateLimiter("redis://127.0.0.1:1/0")  # unreachable: exercises the fallback
    results = [limiter.hit("tenant:t", 3)[0] for _ in range(5)]
    assert results == [True, True, True, False, False]

