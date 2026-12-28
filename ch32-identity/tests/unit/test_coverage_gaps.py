"""Behaviour tests for auth and rate-limit branches not reached elsewhere. No network, no Redis."""

from unittest.mock import MagicMock

import pytest
import redis

from agentic.core.config import Settings
from agentic.identity.auth import Principal, hash_password, verify_password
from agentic.identity.ratelimit import RateLimiter

SETTINGS = Settings(jwt_secret="test-secret-that-is-long-enough-0123456789")


def _principal(permissions: frozenset[str]) -> Principal:
    return Principal(
        user_id="u1",
        username="alice",
        display_name="Alice",
        tenant_id="t1",
        tenant_slug="acme",
        roles=("business_user",),
        permissions=permissions,
    )


def test_principal_has_reports_granted_permissions_only():
    principal = _principal(frozenset({"approvals:decide"}))
    assert principal.has("approvals:decide") is True
    assert principal.has("tools:manage") is False


def test_verify_password_rejects_unknown_scheme_even_with_correct_digest():
    stored = hash_password("correct horse")
    md5_stored = stored.replace("pbkdf2_sha256", "md5", 1)
    assert verify_password("correct horse", stored) is True
    assert verify_password("correct horse", md5_stored) is False


def test_rate_limiter_rejects_invalid_redis_url_and_falls_back_in_process():
    limiter = RateLimiter("bad-scheme://nowhere")
    assert limiter._redis is None
    assert limiter.ping() is False
    results = [limiter.hit("tenant:x", 2)[0] for _ in range(3)]
    assert results == [True, True, False]


def test_ping_is_false_without_a_client():
    limiter = RateLimiter("bad-scheme://nowhere")
    assert limiter.ping() is False


def test_ping_reports_true_when_redis_answers():
    limiter = RateLimiter("bad-scheme://nowhere")
    limiter._redis = MagicMock()
    limiter._redis.ping.return_value = True
    assert limiter.ping() is True


def test_ping_reports_false_when_redis_raises():
    limiter = RateLimiter("bad-scheme://nowhere")
    limiter._redis = MagicMock()
    limiter._redis.ping.side_effect = redis.ConnectionError("down")
    assert limiter.ping() is False


def test_hit_with_redis_sets_expiry_on_first_request_of_window():
    limiter = RateLimiter("bad-scheme://nowhere")
    fake = MagicMock()
    fake.incr.side_effect = [1, 2, 3]
    limiter._redis = fake

    assert limiter.hit("tenant:r", 2) == (True, 1)
    assert limiter.hit("tenant:r", 2) == (True, 0)
    assert limiter.hit("tenant:r", 2) == (False, 0)

    key = fake.incr.call_args_list[0].args[0]
    assert key.startswith("rl:tenant:r:")
    fake.expire.assert_called_once_with(key, 65)


def test_hit_with_redis_falls_back_to_in_process_when_redis_errors():
    limiter = RateLimiter("bad-scheme://nowhere")
    fake = MagicMock()
    fake.incr.side_effect = redis.ConnectionError("down")
    limiter._redis = fake
    assert limiter.hit("tenant:f", 1) == (True, 0)
    assert limiter.hit("tenant:f", 1) == (False, 0)
    fake.expire.assert_not_called()
