"""HTTP error mapping in ScoutingClient._handle_response."""

import pytest
import requests

from scouts_cli.client.errors import NotFoundError, RateLimitError, ScoutingError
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


HTML_404 = b'<!DOCTYPE HTML PUBLIC "-//W3C//DTD HTML 4.01//EN"><title>Requested URL cannot be found</title>'


class _StubAuth:
    def get_token(self):
        return "header.payload.sig"


def test_session_sends_scouts_cli_user_agent():
    # api.scouting.org answers python-requests' default user-agent with an
    # HTML 404 page (issue #3).
    client = ScoutingClient.__new__(ScoutingClient)
    client.auth = _StubAuth()
    ua = client._create_authenticated_session().headers["User-Agent"]
    assert "ScoutsCLI" in ua
    assert not ua.startswith("python-requests")


@pytest.mark.parametrize("status", [200, 404])
def test_html_page_instead_of_json_is_a_clear_error(status):
    client = ScoutingClient.__new__(ScoutingClient)
    with pytest.raises(ScoutingError) as exc:
        client._handle_response(_response(status, HTML_404,
                                          {"Content-Type": "text/html"}))
    assert not isinstance(exc.value, NotFoundError)
    assert "HTML page instead of JSON" in str(exc.value)
    assert "<!DOCTYPE" not in str(exc.value)
    assert "Requested URL cannot be found" in str(exc.value)
