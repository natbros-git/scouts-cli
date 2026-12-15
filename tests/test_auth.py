"""Token storage and browser-auth error reporting."""

import base64
import json
import os
import stat
import sys
import time

import pytest

import scouts_cli.client.auth as auth_mod
from scouts_cli.client.auth import ScoutingAuth
from scouts_cli.client.errors import AuthenticationError, BrowserAuthError


def _jwt(exp):
    def b64(d):
        return base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip("=")
    return f"{b64({'alg': 'none'})}.{b64({'exp': exp, 'uid': 1})}.sig"


@pytest.fixture
def token_file(tmp_path, monkeypatch):
    path = tmp_path / "token.json"
    monkeypatch.setattr(auth_mod, "TOKEN_DIR", str(tmp_path))
    monkeypatch.setattr(auth_mod, "TOKEN_FILE", str(path))
    return path


def test_token_about_to_expire_is_treated_as_expired(token_file):
    a = ScoutingAuth()
    a.login_with_token(_jwt(int(time.time()) + 30))
    assert a.get_token_info()["is_expired"] is True


def test_token_with_time_left_is_valid(token_file):
    a = ScoutingAuth()
    a.login_with_token(_jwt(int(time.time()) + 3600))
    assert a.get_token_info()["is_expired"] is False


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX permissions")
def test_token_file_is_created_owner_only(token_file, monkeypatch):
    seen = {}
    real_open = os.open

    def spy_open(path, flags, mode=0o777, *a, **k):
        if str(path) == str(token_file):
            seen["mode"] = mode
            seen["creates"] = bool(flags & os.O_CREAT)
        return real_open(path, flags, mode, *a, **k)

    monkeypatch.setattr(auth_mod.os, "open", spy_open)
    ScoutingAuth().login_with_token(_jwt(int(time.time()) + 3600))
    assert seen == {"mode": 0o600, "creates": True}
    assert stat.S_IMODE(os.stat(token_file).st_mode) == 0o600


def test_browser_auth_failure_reason_is_reported(token_file, monkeypatch):
    import scouts_cli.client.browser_auth as ba

    def boom(verbose=False):
        raise BrowserAuthError("Chrome executable not found")

    monkeypatch.setattr(ba, "acquire_token_via_browser", boom)
    monkeypatch.delenv("SCOUTS_NO_BROWSER", raising=False)
    with pytest.raises(AuthenticationError) as exc:
        ScoutingAuth().get_token()
    assert "Chrome executable not found" in exc.value.message
