"""CLI wiring for bulk-entry --approve."""

import json
import sys

import scouts_cli.main as cli
import scouts_cli.utils.safety as safety


class FakeClient:
    def __init__(self, verbose=False):
        pass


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


def test_cli_approve_sends_portal_approval_fields(monkeypatch, capsys):
    req = _dry_run(monkeypatch, capsys, ["--approve"])
    assert req["approved"] is True
    assert "leaderApprovedDate" in req
    assert "leaderApprovedUserId" not in req


def test_cli_without_approve_sends_no_approval(monkeypatch, capsys):
    req = _dry_run(monkeypatch, capsys, [])
    assert "approved" not in req


class WritingClient:
    """Fake API client for a real (non-dry-run) submit."""
    response = []
    posted = None

    def __init__(self, verbose=False):
        pass

    def mark_requirements_complete(self, adventure_id, entries):
        WritingClient.posted = entries
        return WritingClient.response


def _no_dialog(*a, **k):
    raise AssertionError("bulk entry must not ask for confirmation")


def _submit(monkeypatch, capsys, response):
    audit = []
    WritingClient.posted = None
    WritingClient.response = response
    monkeypatch.setattr(cli, "ScoutingClient", WritingClient)
    monkeypatch.setattr(cli, "ScoutContext", FakeContext)
    monkeypatch.setattr(safety, "_show_gui_dialog", _no_dialog)
    monkeypatch.setattr("builtins.input", _no_dialog)
    monkeypatch.setattr(cli, "log_outcome", lambda *a, **k: audit.append((a, k)))
    monkeypatch.setattr(sys, "argv", [
        "scouts", "advancement", "bulk-entry", "--org", "org-1",
        "--adventure", "124", "--version-id", "287", "--users", "111",
        "--requirements", "2632", "--date", "2026-02-15", "--approve"])
    code = 0
    try:
        cli.main()
    except SystemExit as e:
        code = e.code or 0
    return code, json.loads(capsys.readouterr().out), audit


OK = [{"userId": 111, "status": "Leader Approved", "requirements": [
    {"id": 2632, "status": "Success", "message": "ok"}]}]
PARTIAL = [{"userId": 111, "status": "Started", "requirements": [
    {"id": 2632, "status": "Fail", "message": "Scout is not a member of this unit."}]}]


def test_submit_writes_without_confirmation(monkeypatch, capsys):
    code, out, audit = _submit(monkeypatch, capsys, OK)
    assert code == 0
    assert WritingClient.posted is not None
    assert out["metadata"]["summary"]["requirementsUpdated"] == 1


def test_submit_is_recorded_in_the_audit_log(monkeypatch, capsys):
    _, _, audit = _submit(monkeypatch, capsys, OK)
    (args, kwargs), = audit
    assert args[0] == "bulk-entry" and args[2] == "written"
    assert kwargs["targets"]["user_ids"] == [111]
    assert kwargs["targets"]["requirement_ids"] == [2632]
    assert kwargs["targets"]["approve"] is True


def test_real_failures_exit_nonzero(monkeypatch, capsys):
    code, out, audit = _submit(monkeypatch, capsys, PARTIAL)
    assert code == 3
    assert out["metadata"]["summary"]["failures"][0]["requirementId"] == 2632
    assert audit[0][0][2] == "partial"
