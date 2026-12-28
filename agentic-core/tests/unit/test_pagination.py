import base64
import json
from datetime import datetime, timezone
from uuid import uuid4

import pytest

from agentic.core.errors import AppError
from agentic.core.pagination import decode_cursor, encode_cursor, page_of

WHEN = datetime(2026, 12, 1, 9, 30, tzinfo=timezone.utc)


def _raw_cursor(payload: str) -> str:
    return base64.urlsafe_b64encode(payload.encode()).decode().rstrip("=")


def test_encoded_cursor_is_url_safe_and_unpadded():
    cursor = encode_cursor(WHEN, uuid4())
    assert "=" not in cursor
    assert "+" not in cursor and "/" not in cursor


def test_cursor_round_trip_preserves_timestamp_and_id():
    rid = str(uuid4())
    when, got_id = decode_cursor(encode_cursor(WHEN, rid))
    assert when == WHEN
    assert got_id == rid


@pytest.mark.parametrize(
    "bad",
    [
        "not-a-cursor",
        "!!!",
        _raw_cursor("not json"),
        _raw_cursor(json.dumps({"t": WHEN.isoformat()})),  # missing id
        _raw_cursor(json.dumps({"t": "yesterday", "i": str(uuid4())})),  # bad timestamp
        _raw_cursor(json.dumps({"t": WHEN.isoformat(), "i": "42"})),  # id is not a UUID
    ],
)
def test_invalid_cursor_raises_422(bad):
    with pytest.raises(AppError) as exc:
        decode_cursor(bad)
    assert exc.value.status_code == 422
    assert exc.value.code == "INVALID_CURSOR"


def test_page_of_returns_next_cursor_when_extra_row_present():
    rows = [
        {"id": uuid4(), "created_at": WHEN},
        {"id": uuid4(), "created_at": WHEN},
        {"id": uuid4(), "created_at": WHEN},
    ]
    page = page_of(rows, limit=2)
    assert page["items"] == rows[:2]
    when, rid = decode_cursor(page["next_cursor"])
    assert when == WHEN
    assert rid == str(rows[1]["id"])


def test_page_of_has_no_cursor_when_results_fit():
    rows = [{"id": uuid4(), "created_at": WHEN}]
    assert page_of(rows, limit=1) == {"items": rows, "next_cursor": None}


def test_page_of_empty_input():
    assert page_of([], limit=5) == {"items": [], "next_cursor": None}
