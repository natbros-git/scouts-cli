"""CLI wiring: --approve signs with the logged-in user's uid."""

import json
import sys

import scouts_cli.main as cli


class FakeAuth:
    def get_token_info(self):
        return {"uid": "4242"}


class FakeClient:
    def __init__(self, verbose=False):
        self.auth = FakeAuth()


class FakeContext:
    def exists(self):
        return True

    def is_stale(self):
        return False


def _dry_run(monkeypatch, capsys, extra):
    monkeypatch.setattr(cli, "ScoutingClient", FakeClient)
    monkeypatch.setattr(cli, "ScoutContext", FakeContext)
    monkeypatch.setattr(sys, "argv", [
        "scouts", "advancement", "bulk-entry", "--org", "org-1",
        "--adventure", "124", "--version-id", "287", "--users", "111",
        "--requirements", "2632", "--date", "2026-02-15", "--dry-run", *extra])
    try:
        cli.main()
    except SystemExit as e:
        assert e.code in (0, None)
    out = json.loads(capsys.readouterr().out)
    return out["result"]["entries"][0]["requirements"][0]


def test_cli_approve_uses_token_uid(monkeypatch, capsys):
    req = _dry_run(monkeypatch, capsys, ["--approve"])
    assert req["approved"] is True
    assert req["leaderApprovedUserId"] == 4242


def test_cli_without_approve_sends_no_approval(monkeypatch, capsys):
    req = _dry_run(monkeypatch, capsys, [])
    assert "approved" not in req
