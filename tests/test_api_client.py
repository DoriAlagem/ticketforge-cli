"""Unit tests for the API client. HTTP is mocked - no network needed.

Run:  python -m pytest
"""
import os
import sys
from unittest.mock import MagicMock, patch

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from api_client import APIError, TicketForgeClient  # noqa: E402


def make_response(status=200, json_data=None, headers=None):
    resp = MagicMock()
    resp.status_code = status
    resp.ok = 200 <= status < 300
    resp.headers = headers or {}
    resp.content = b"x" if json_data is not None else b""
    resp.json.return_value = json_data
    return resp


@pytest.fixture
def client():
    return TicketForgeClient("https://example.com/api/tforge", "admin", "secret")


def test_uses_basic_auth(client):
    assert client.session.auth == ("admin", "secret")


def test_list_tickets_returns_next_cursor_when_has_more(client):
    data = {
        "workitems": [{"ref": "TF-1"}],
        "pagination": {"limit": 1, "hasMore": True, "nextCursor": "abc"},
    }
    with patch.object(client.session, "request", return_value=make_response(json_data=data)) as req:
        tickets, cursor = client.list_tickets(limit=1, cursor="prev")
    assert tickets == [{"ref": "TF-1"}]
    assert cursor == "abc"
    assert req.call_args.kwargs["params"] == {"limit": 1, "cursor": "prev"}


def test_list_tickets_no_cursor_on_last_page(client):
    data = {"workitems": [], "pagination": {"hasMore": False, "nextCursor": None}}
    with patch.object(client.session, "request", return_value=make_response(json_data=data)):
        _, cursor = client.list_tickets()
    assert cursor is None


def test_create_sends_null_when_no_dependencies(client):
    data = {"workitem": {"ref": "TF-9", "title": "t"}}
    with patch.object(client.session, "request", return_value=make_response(json_data=data)) as req:
        client.create_ticket("t", "d", depends_on=[])
    assert req.call_args.kwargs["json"] == {"title": "t", "description": "d", "dependsOn": None}


def test_update_omits_dependencies_when_not_changed(client):
    data = {"workitem": {"ref": "TF-9", "stage": "review"}}
    with patch.object(client.session, "request", return_value=make_response(json_data=data)) as req:
        client.update_ticket("TF-9", "t", "d", "review")
    assert "dependsOn" not in req.call_args.kwargs["json"]
    assert req.call_args.args[0] == "PUT"


def test_api_error_uses_server_message_and_code(client):
    body = {"err": "invalid_input", "message": "title is required", "retryable": False}
    with patch.object(client.session, "request", return_value=make_response(400, body)):
        with pytest.raises(APIError) as exc:
            client.get_ticket("TF-1")
    assert exc.value.code == "invalid_input"
    assert "title is required" in str(exc.value)


def test_rate_limit_waits_and_retries(client):
    limited = make_response(429, {"err": "rate_limited"}, {"retry-after": "2"})
    ok = make_response(json_data={"customFields": []})
    waits = []
    client.on_rate_limit = waits.append
    with patch.object(client.session, "request", side_effect=[limited, ok]), patch(
        "api_client.time.sleep"
    ) as sleep:
        assert client.list_custom_fields() == []
    sleep.assert_called_once_with(2)
    assert waits == [2]


def test_tracks_remaining_rate_limit(client):
    resp = make_response(json_data={"customFields": []}, headers={"x-ratelimit-remaining": "7"})
    with patch.object(client.session, "request", return_value=resp):
        client.list_custom_fields()
    assert client.rate_limit_remaining == 7
