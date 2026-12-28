from uuid import uuid4

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from agentic.core.errors import AppError, envelope, install_error_handlers
from agentic.core.observability.context import new_trace_id, set_trace_id


@pytest.fixture
def client():
    app = FastAPI()
    install_error_handlers(app)

    @app.get("/app-error")
    def app_error():
        raise AppError(409, "CONFLICT", "already exists", {"key": "x"})

    @app.get("/number")
    def number(n: int):
        return {"n": n}

    @app.get("/http/{status}")
    def http_error(status: int):
        raise HTTPException(status_code=status, detail=f"status {status}")

    @app.get("/boom")
    def boom():
        raise RuntimeError("database password is hunter2")

    return TestClient(app, raise_server_exceptions=False)


def test_app_error_uses_stable_envelope(client):
    set_trace_id("trace-abc")
    r = client.get("/app-error")
    assert r.status_code == 409
    body = r.json()
    assert body["code"] == "CONFLICT"
    assert body["message"] == "already exists"
    assert body["details"] == {"key": "x"}
    assert body["trace_id"] == "trace-abc"


def test_validation_error_lists_field_problems(client):
    r = client.get("/number", params={"n": "not-an-int"})
    assert r.status_code == 422
    body = r.json()
    assert body["code"] == "VALIDATION_ERROR"
    assert body["message"] == "Request validation failed"
    assert len(body["details"]) == 1
    detail = body["details"][0]
    assert detail["loc"] == ["query", "n"]
    assert detail["type"] == "int_parsing"
    assert detail["msg"]


@pytest.mark.parametrize(
    "status, code",
    [(401, "UNAUTHENTICATED"), (403, "FORBIDDEN"), (404, "NOT_FOUND"), (405, "METHOD_NOT_ALLOWED"), (418, "HTTP_ERROR")],
)
def test_http_exceptions_map_to_codes(client, status, code):
    r = client.get(f"/http/{status}")
    assert r.status_code == status
    assert r.json()["code"] == code
    assert r.json()["message"] == f"status {status}"


def test_unhandled_exception_returns_generic_500_without_leaking_details(client):
    r = client.get("/boom")
    assert r.status_code == 500
    body = r.json()
    assert body["code"] == "INTERNAL_ERROR"
    assert "hunter2" not in r.text
    assert "trace_id" in body


def test_app_error_defaults_to_no_details():
    err = AppError(400, "BAD", "bad input")
    assert err.status_code == 400
    assert err.code == "BAD"
    assert err.message == "bad input"
    assert err.details is None
    assert str(err) == "bad input"


def test_envelope_shape_and_trace_id_from_context():
    set_trace_id("ctx-trace")
    assert envelope("X", "msg", [1]) == {
        "code": "X",
        "message": "msg",
        "trace_id": "ctx-trace",
        "details": [1],
    }
    assert envelope("X", "msg")["details"] is None


def test_new_trace_id_reuses_valid_traceparent():
    trace = uuid4().hex
    header = f"00-{trace}-00f067aa0ba902b7-01"
    assert new_trace_id(header) == trace


@pytest.mark.parametrize("header", ["garbage", "00-short-00f067aa0ba902b7-01", "00-a-b"])
def test_new_trace_id_mints_new_id_for_invalid_traceparent(header):
    minted = new_trace_id(header)
    assert len(minted) == 32
    assert minted != header


def test_every_error_response_carries_x_trace_id():
    app = FastAPI()
    install_error_handlers(app)

    @app.get("/app-error")
    def app_error():
        raise AppError(409, "CONFLICT", "already exists")

    @app.get("/number")
    def number(n: int):
        return {"n": n}

    @app.get("/missing")
    def missing():
        raise HTTPException(status_code=404, detail="nope")

    @app.get("/boom")
    def boom():
        raise RuntimeError("secret internals")

    client = TestClient(app, raise_server_exceptions=False)
    set_trace_id("hdr-trace")
    for path, params, status in [
        ("/app-error", None, 409),
        ("/number", {"n": "x"}, 422),
        ("/missing", None, 404),
        ("/boom", None, 500),
    ]:
        r = client.get(path, params=params)
        assert r.status_code == status
        assert r.headers["X-Trace-Id"] == "hdr-trace"
        assert r.json()["trace_id"] == r.headers["X-Trace-Id"]


def test_unhandled_500_response_has_x_trace_id_header():
    app = FastAPI()
    install_error_handlers(app)

    @app.get("/boom")
    def boom():
        raise RuntimeError("database password is hunter2")

    set_trace_id("trace-500")
    r = TestClient(app, raise_server_exceptions=False).get("/boom")
    assert r.status_code == 500
    assert r.headers["X-Trace-Id"] == "trace-500"
    assert r.json()["trace_id"] == "trace-500"
    assert "hunter2" not in r.text
