"""HTTP error mapping in ScoutingClient._handle_response."""

import pytest
import requests

from scouts_cli.client.errors import RateLimitError
from scouts_cli.client.scouting_client import ScoutingClient


def _response(status, body=b"", headers=None):
    r = requests.Response()
    r.status_code = status
    r._content = body
    r.headers.update(headers or {})
    return r


def test_rate_limit_carries_retry_after_seconds():
    client = ScoutingClient.__new__(ScoutingClient)
    with pytest.raises(RateLimitError) as exc:
        client._handle_response(_response(429, b'{"message":"slow down"}',
                                          {"Retry-After": "12"}))
    assert exc.value.metadata["retry_after"] == 12
    assert "12 seconds" in exc.value.suggestion


def test_multi_status_body_is_returned():
    client = ScoutingClient.__new__(ScoutingClient)
    assert client._handle_response(_response(207, b'[{"userId": 1}]')) == [{"userId": 1}]
